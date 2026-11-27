// BirdSync ESP32 firmware: sleeps almost always, samples on schedule, manages the
// two batteries, listens on Bluetooth and powers the Raspberry Pi on demand.
// Not yet tested on hardware.
#include <Arduino.h>
#include <Adafruit_BME280.h>
#include <Adafruit_SHT4x.h>
#include <BH1750.h>
#include <DallasTemperature.h>
#include <HX711.h>
#include <LittleFS.h>
#include <NimBLEDevice.h>
#include <OneWire.h>
#include <Preferences.h>
#include <RTClib.h>
#include <Wire.h>
#include <driver/gpio.h>
#include <esp_sleep.h>
#include <esp_system.h>
#include <sys/time.h>

#include <algorithm>
#include <sstream>

#include "core.h"
#include "monitors.h"
#include "pins.h"
#include "smart.h"
#include "trace.h"

namespace {

#define NUS_SERVICE "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
#define NUS_RX "6e400002-b5a3-f393-e0a9-e50e24dcca9e"
#define NUS_TX "6e400003-b5a3-f393-e0a9-e50e24dcca9e"

constexpr uint32_t BLE_IDLE_TIMEOUT_S = 300;

// Sample log in flash: fixed-size records in a ring, so wear stays even.
class FlashStore : public bs::SampleStore {
 public:
  static constexpr uint32_t SLOTS = 2016;  // two weeks at 10 minutes
  void begin(uint32_t next) {
    next_ = next ? next : 1;
    File old = LittleFS.open("/log.bin", "r");
    // a log written with another record layout is started again
    bool usable = old && old.size() == SLOTS * sizeof(bs::Sample);
    if (old) old.close();
    if (!usable) {
      File f = LittleFS.open("/log.bin", "w");
      bs::Sample empty;
      for (uint32_t i = 0; i < SLOTS; i++) f.write(reinterpret_cast<uint8_t *>(&empty), sizeof empty);
    }
  }
  uint32_t next() const { return next_; }
  void add(bs::Sample &s) override {
    s.seq = next_++;
    File f = LittleFS.open("/log.bin", "r+");
    if (!f) return;
    f.seek((s.seq % SLOTS) * sizeof s);
    f.write(reinterpret_cast<uint8_t *>(&s), sizeof s);
  }
  std::vector<bs::Sample> since(uint32_t seq, size_t max) override {
    std::vector<bs::Sample> out;
    File f = LittleFS.open("/log.bin", "r");
    if (!f) return out;
    uint32_t first = next_ > SLOTS ? next_ - SLOTS : 1;
    for (uint32_t i = std::max(seq + 1, first); i < next_ && out.size() < max; i++) {
      bs::Sample s;
      f.seek((i % SLOTS) * sizeof s);
      if (f.read(reinterpret_cast<uint8_t *>(&s), sizeof s) == sizeof s && s.seq == i)
        out.push_back(s);
    }
    return out;
  }

 private:
  uint32_t next_ = 1;
};

// ------------------------------------------------- state kept during deep sleep
RTC_DATA_ATTR bool rtcValid = false;
// raw bytes: no constructor may touch this memory after a wake-up
RTC_DATA_ATTR uint8_t rtcCtl[sizeof(bs::Controller::State)];
RTC_DATA_ATTR float rtcSoc[2] = {-1, -1};
RTC_DATA_ATTR double rtcCharge[2] = {0, 0};
RTC_DATA_ATTR uint32_t rtcNextSample = 0;
RTC_DATA_ATTR uint32_t rtcNextSeq = 1;
RTC_DATA_ATTR uint8_t rtcSmart[sizeof(bs::Smart::State)];

bs::Controller ctl;
bs::PiPower piPower;
FlashStore store;
bs::Smart smart;
bs::PowerTrace trace;
bs::Protocol proto(ctl, piPower, store, smart, trace);
bs::SocEstimator soc[2];
bs::BeamCounter beams;

Preferences prefs;
RTC_DS3231 rtc;
Adafruit_SHT4x sht;
Adafruit_BME280 bme;
BH1750 light;
HX711 scale;
OneWire oneWire(PIN_ONEWIRE);
DallasTemperature probes(&oneWire);
mon::Ina228 inaBank[2] = {{0x40}, {0x41}};
mon::Ina219 inaSolar{0x45};

NimBLECharacteristic *txChar = nullptr;
volatile bool bleConnected = false;
volatile uint32_t bleLastActivity = 0;
QueueHandle_t bleLines;
bool bleStarted = false;
HardwareSerial piSerial(2);

uint32_t now() { return static_cast<uint32_t>(time(nullptr)); }

// The Wire library locks single transactions, but its receive buffer is read
// afterwards: every I2C user takes this lock, because the voltage sampler runs
// beside the main loop.
SemaphoreHandle_t i2cMutex;
struct I2cLock {
  I2cLock() { xSemaphoreTake(i2cMutex, portMAX_DELAY); }
  ~I2cLock() { xSemaphoreGive(i2cMutex); }
};

// -------------------------------------------------------------- voltage sampler
struct Reading {
  uint16_t mv = 0, ma = 0;  // lowest voltage and highest draw since the last one sent
  uint32_t ms = 0;
};
constexpr uint32_t SAMPLE_PERIOD_MS = 4;
constexpr uint32_t TRACE_SAVE_MS = 30000;
QueueHandle_t readings;
volatile bool sampling = false;
volatile int sampledBank = 0;

bool readBank(int bank, uint16_t &mv, uint16_t &ma) {
  float v = 0, current = 0;
  I2cLock lock;
  if (!inaBank[bank].volts(v) || !inaBank[bank].milliamps(current)) return false;
  mv = static_cast<uint16_t>(v * 1000);
  ma = current < 0 ? static_cast<uint16_t>(std::min(-current, 65000.0f)) : 0;  // negative: draining
  return true;
}

// On the other core, so a slow sensor or Bluetooth reply cannot hide a dip.
void samplerTask(void *) {
  Reading held;
  uint32_t last = 0;
  for (;;) {
    if (!sampling) {
      held = Reading{};
      last = 0;
      vTaskDelay(pdMS_TO_TICKS(50));
      continue;
    }
    uint16_t mv, ma;
    if (readBank(sampledBank, mv, ma)) {
      uint32_t t = millis();
      held.ms += last ? t - last : SAMPLE_PERIOD_MS;
      last = t;
      if (!held.mv || mv < held.mv) held.mv = mv;
      held.ma = std::max(held.ma, ma);
      // a full queue keeps accumulating here: no minimum is lost
      if (xQueueSend(readings, &held, 0) == pdTRUE) held = Reading{};
    }
    vTaskDelay(pdMS_TO_TICKS(SAMPLE_PERIOD_MS));
  }
}

void drainReadings() {
  Reading r;
  while (xQueueReceive(readings, &r, 0) == pdTRUE)
    trace.sample(r.mv, r.ma, r.ms, ctl.cfg.sag_mv);
}

void saveTrace() {
  File f = LittleFS.open("/power.bin", "w");
  if (f) f.write(reinterpret_cast<const uint8_t *>(&trace.state()), sizeof(bs::PowerTrace::State));
}

void loadTrace() {
  static bs::PowerTrace::State saved;  // too large for the stack
  File f = LittleFS.open("/power.bin", "r");
  if (!f || f.size() != sizeof saved ||
      f.read(reinterpret_cast<uint8_t *>(&saved), sizeof saved) != sizeof saved)
    return;
  f.close();
  trace.restore(saved);
  if (trace.open()) {  // the house restarted in the middle of a session
    trace.recover(esp_reset_reason() == ESP_RST_BROWNOUT);
    saveTrace();
  }
}

// One second of readings at rest, taken just before the Pi gets power.
void startTrace(uint32_t t) {
  xQueueReset(readings);
  trace.arm();
  for (int i = 0; i < 40; i++) {
    uint16_t mv, ma;
    sampledBank = ctl.save().supply;
    if (readBank(sampledBank, mv, ma)) trace.rest(mv, ma, 25);
    delay(25);
  }
  trace.begin(t, sampledBank, proto.inputs.bank[sampledBank].soc);
  saveTrace();
  sampling = true;
}

void stopTrace(uint32_t t) {
  sampling = false;
  delay(2 * SAMPLE_PERIOD_MS);
  drainReadings();
  trace.end(t);
  saveTrace();
}

void setClock(uint32_t t) {
  timeval tv{static_cast<time_t>(t), 0};
  settimeofday(&tv, nullptr);
}


// ------------------------------------------------------------------- settings
void loadConfig() {
  String saved = prefs.getString("config", "");
  std::istringstream in(saved.c_str());
  std::vector<std::pair<std::string, std::string>> items;
  std::string kv;
  while (in >> kv) {
    size_t eq = kv.find('=');
    if (eq != std::string::npos) items.emplace_back(kv.substr(0, eq), kv.substr(eq + 1));
  }
  for (int pass = 0; pass < 2; pass++)  // thresholds depend on each other
    for (auto &i : items) ctl.cfg.set(i.first, i.second);
}

// -------------------------------------------------------------------- outputs
void drive(int pin, bool high) {
  pinMode(pin, OUTPUT);
  digitalWrite(pin, high);
  gpio_hold_dis(static_cast<gpio_num_t>(pin));  // release after setting: no glitch
}

void apply(const bs::Outputs &o) {
  // connect before disconnecting so the bus never drops
  if (o.load[0]) drive(PIN_LOAD_A_OFF, LOW);
  if (o.load[1]) drive(PIN_LOAD_B_OFF, LOW);
  delay(5);
  if (!o.load[0]) drive(PIN_LOAD_A_OFF, HIGH);
  if (!o.load[1]) drive(PIN_LOAD_B_OFF, HIGH);
  // solar: break before make
  if (o.charge_bank != 0) drive(PIN_SOLAR_A_OFF, HIGH);
  if (o.charge_bank != 1) drive(PIN_SOLAR_B_ON, LOW);
  delay(5);
  if (o.charge_bank == 0) drive(PIN_SOLAR_A_OFF, LOW);
  if (o.charge_bank == 1) drive(PIN_SOLAR_B_ON, HIGH);
  drive(PIN_PI_POWER, piPower.powered());
}

// ---------------------------------------------------------------------- scale
float gramsFrom(long raw) {
  float factor = prefs.getFloat("scale_f", 420.0f);  // counts per gram: calibrate
  return (raw - prefs.getLong("scale_o", 0)) / factor;
}

// Reads the scale for activity detection without blocking the beam counter:
// power up, come back when a conversion is ready, power down.
uint32_t scaleStarted = 0;
void startWeighing() {
  if (!ctl.cfg.activity || scaleStarted || ctl.level() == bs::Level::Survival) return;
  scale.power_up();
  scaleStarted = millis() | 1;
}
void finishWeighing() {
  if (!scaleStarted) return;
  if (scale.is_ready()) smart.weigh(now(), gramsFrom(scale.read()), ctl.cfg);
  else if (millis() - scaleStarted < 800) return;
  scale.power_down();
  scaleStarted = 0;
}

// -------------------------------------------------------------------- sensing
void readBatteries() {
  probes.requestTemperatures();
  for (int i = 0; i < 2; i++) {
    bs::Bank &b = proto.inputs.bank[i];
    float v = b.volts, ma = 0;
    double mah = rtcCharge[i];
    {
      I2cLock lock;
      inaBank[i].volts(v);
      inaBank[i].milliamps(ma);
      inaBank[i].charge_mah(mah);
    }
    float delta = soc[i].soc < 0 ? 0 : static_cast<float>(mah - rtcCharge[i]);
    rtcCharge[i] = mah;
    b.volts = v;
    b.current_ma = ma;
    b.soc = soc[i].update(delta, v, ma);
    rtcSoc[i] = soc[i].soc;
    float t = probes.getTempCByIndex(i);
    // a missing probe blocks charging: report a temperature outside the window
    b.temp_c = t == DEVICE_DISCONNECTED_C ? -100 : t;
  }
  I2cLock lock;
  proto.inputs.solar_w = inaSolar.watts();
}

void takeSample() {
  bs::Sample s;
  s.t = now();
  sensors_event_t h, t;
  bs::Environment env;
  {
    I2cLock lock;
    env.nest_ok = sht.getEvent(&h, &t);
  }
  if (env.nest_ok) {
    s.nest_c = t.temperature;
    s.nest_rh = h.relative_humidity;
    proto.inputs.nest_c = t.temperature;
  }
  {
    I2cLock lock;
    bme.takeForcedMeasurement();
    s.out_c = bme.readTemperature();
    s.out_rh = bme.readHumidity();
    s.hpa = bme.readPressure() / 100.0f;
  }
  env.out_ok = !isnan(s.out_c) && !isnan(s.hpa);
  if (!env.out_ok) s.out_c = s.out_rh = s.hpa = 0;
  else proto.inputs.outdoor_c = s.out_c;
  {
    I2cLock lock;
    light.configure(BH1750::ONE_TIME_HIGH_RES_MODE);
  }
  delay(180);
  {
    I2cLock lock;
    s.lux = light.readLightLevel();
  }
  scale.power_up();
  if (scale.wait_ready_timeout(600)) {
    s.weight_g = gramsFrom(scale.read_average(5));
  }
  scale.power_down();
  scaleStarted = 0;
  s.soc_a = proto.inputs.bank[0].soc;
  s.soc_b = proto.inputs.bank[1].soc;
  s.solar_w = proto.inputs.solar_w;
  s.entries = beams.entries;
  s.exits = beams.exits;
  smart.passages(s.t, beams.entries, ctl.cfg);
  beams.entries = beams.exits = 0;
  env.nest_c = s.nest_c;
  env.nest_rh = s.nest_rh;
  env.out_c = s.out_c;
  env.out_rh = s.out_rh;
  env.hpa = s.hpa;
  smart.sense(s.t, env, ctl.cfg);
  smart.fill(s);
  store.add(s);
  rtcNextSeq = store.next();
  proto.latest = s;
}

void controlStep() {
  uint32_t t = now();
  proto.inputs.advice = smart.advice(ctl.cfg);
  proto.outputs = ctl.step(t, proto.inputs);
  bool wasOn = piPower.powered();
  piPower.step(t, proto.outputs.want_pi, digitalRead(PIN_PI_HALTED));
  sampledBank = ctl.save().supply;
  if (!wasOn && piPower.powered() && ctl.cfg.power_trace) startTrace(t);  // before apply()
  apply(proto.outputs);
  if (wasOn && !piPower.powered() && trace.open()) stopTrace(t);
  if (proto.config_dirty) {
    prefs.putString("config", ctl.cfg.dump().c_str());
    proto.config_dirty = false;
  }
  if (proto.new_time) {
    setClock(proto.new_time);
    {
      I2cLock lock;
      rtc.adjust(DateTime(proto.new_time));
    }
    rtcNextSample = 0;
    proto.new_time = 0;
  }
  if (proto.tare_requested) {
    scale.power_up();
    if (scale.wait_ready_timeout(1000)) prefs.putLong("scale_o", scale.read_average(10));
    scale.power_down();
    proto.tare_requested = false;
  }
}

// ------------------------------------------------------------------ bluetooth
class ServerEvents : public NimBLEServerCallbacks {
  void onConnect(NimBLEServer *, NimBLEConnInfo &) override {
    bleConnected = true;
    bleLastActivity = millis();
  }
  void onDisconnect(NimBLEServer *, NimBLEConnInfo &, int) override { bleConnected = false; }
};

class RxEvents : public NimBLECharacteristicCallbacks {
  void onWrite(NimBLECharacteristic *c, NimBLEConnInfo &) override {
    char line[208] = {0};
    std::string v = c->getValue();
    strncpy(line, v.c_str(), sizeof line - 1);
    line[strcspn(line, "\r\n")] = 0;
    xQueueSend(bleLines, line, 0);
    bleLastActivity = millis();
  }
};

void startBle() {
  uint32_t pin = prefs.getUInt("pin", 0);
  if (!pin) {  // random pairing code, created once; read it on the USB console
    pin = 100000 + esp_random() % 900000;
    prefs.putUInt("pin", pin);
  }
  Serial.printf("Bluetooth pairing code: %06u\n", static_cast<unsigned>(pin));
  NimBLEDevice::init("BirdSync");
  NimBLEDevice::setSecurityAuth(true, true, true);  // bonding, MITM, secure connections
  NimBLEDevice::setSecurityPasskey(pin);
  NimBLEDevice::setSecurityIOCap(BLE_HS_IO_DISPLAY_ONLY);
  NimBLEServer *server = NimBLEDevice::createServer();
  server->setCallbacks(new ServerEvents());
  server->advertiseOnDisconnect(false);
  NimBLEService *svc = server->createService(NUS_SERVICE);
  NimBLECharacteristic *rx = svc->createCharacteristic(
      NUS_RX, NIMBLE_PROPERTY::WRITE | NIMBLE_PROPERTY::WRITE_ENC | NIMBLE_PROPERTY::WRITE_AUTHEN);
  rx->setCallbacks(new RxEvents());
  txChar = svc->createCharacteristic(NUS_TX, NIMBLE_PROPERTY::NOTIFY);
  svc->start();
  NimBLEAdvertising *adv = NimBLEDevice::getAdvertising();
  adv->addServiceUUID(NUS_SERVICE);
  adv->setName("BirdSync");
  adv->enableScanResponse(true);
  adv->start();
  bleStarted = true;
}

void bleReply(const std::string &text) {
  std::string out = text + "\n";
  for (size_t i = 0; i < out.size(); i += 20) {  // safe for the smallest MTU
    txChar->setValue(reinterpret_cast<const uint8_t *>(out.data()) + i,
                     std::min<size_t>(20, out.size() - i));
    txChar->notify();
    delay(15);
  }
}

void serveLinks() {
  char line[208];
  while (bleStarted && xQueueReceive(bleLines, line, 0) == pdTRUE) {
    if (strncmp(line, "WIFI?", 5) == 0 || strncmp(line, "BYE", 3) == 0) {
      bleReply("ERR pi_only");  // these two belong to the wired Pi link
      continue;
    }
    drainReadings();
    std::string r = proto.handle(line, now());
    controlStep();
    bleReply(r);
  }
  static String buf;
  while (piPower.powered() && piSerial.available()) {
    char c = piSerial.read();
    if (c == '\n') {
      drainReadings();  // so a mark applies from this moment on
      std::string r = proto.handle(buf.c_str(), now());
      buf = "";
      controlStep();
      piSerial.println(r.c_str());
    } else if (c != '\r' && buf.length() < 220) {
      buf += c;
    }
  }
}

// ---------------------------------------------------------------------- sleep
void goToSleep() {
  if (bleStarted) NimBLEDevice::deinit(true);
  bs::Controller::State state = ctl.save();
  memcpy(rtcCtl, &state, sizeof state);
  memcpy(rtcSmart, &smart.state(), sizeof(bs::Smart::State));
  rtcValid = true;
  scale.power_down();
  for (int pin : {PIN_LOAD_A_OFF, PIN_LOAD_B_OFF, PIN_SOLAR_A_OFF, PIN_SOLAR_B_ON,
                  PIN_PI_POWER, PIN_BEAM_LED, PIN_HX711_SCK})
    gpio_hold_en(static_cast<gpio_num_t>(pin));
  gpio_deep_sleep_hold_en();
  uint32_t t = now();
  uint32_t toSample = rtcNextSample > t ? rtcNextSample - t : 1;
  uint32_t secs = std::min<uint32_t>(toSample, ctl.cfg.ble_period_s);
  esp_sleep_enable_timer_wakeup(static_cast<uint64_t>(secs) * 1000000ULL);
  esp_sleep_enable_ext0_wakeup(static_cast<gpio_num_t>(PIN_BUTTON), 0);
  esp_deep_sleep_start();
}

}  // namespace

void setup() {
  Serial.begin(115200);
  pinMode(PIN_PI_HALTED, INPUT);
  pinMode(PIN_BUTTON, INPUT);
  pinMode(PIN_BEAM_OUTER, INPUT);
  pinMode(PIN_BEAM_INNER, INPUT);
  drive(PIN_BEAM_LED, LOW);
  bleLines = xQueueCreate(8, 208);
  i2cMutex = xSemaphoreCreateMutex();
  readings = xQueueCreate(256, sizeof(Reading));

  Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL);
  prefs.begin("birdsync");
  loadConfig();
  LittleFS.begin(true);
  store.begin(rtcValid ? rtcNextSeq : prefs.getUInt("seq", 1));
  loadTrace();

  if (rtc.begin() && !rtc.lostPower()) setClock(rtc.now().unixtime());
  sht.begin();
  bme.begin(0x76, &Wire);
  bme.setSampling(Adafruit_BME280::MODE_FORCED);
  light.begin(BH1750::ONE_TIME_HIGH_RES_MODE, 0x23, &Wire);
  scale.begin(PIN_HX711_DT, PIN_HX711_SCK);
  probes.begin();
  for (int i = 0; i < 2; i++) {
    if (!rtcValid) inaBank[i].begin();
    soc[i].soc = rtcValid ? rtcSoc[i] : prefs.getFloat(i ? "soc_b" : "soc_a", -1);
    if (!rtcValid) inaBank[i].charge_mah(rtcCharge[i]);
  }
  if (rtcValid) {
    bs::Controller::State state;
    memcpy(&state, rtcCtl, sizeof state);
    ctl.restore(state);
  }
  {  // what was learned: from sleep memory, or from flash after a power cut
    static bs::Smart::State learned;
    if (rtcValid) {
      memcpy(&learned, rtcSmart, sizeof learned);
      smart.restore(learned);
    } else if (prefs.getBytesLength("smart") == sizeof learned) {
      prefs.getBytes("smart", &learned, sizeof learned);
      smart.restore(learned);
    }
  }
  piSerial.setPins(PIN_PI_RX, PIN_PI_TX);
  xTaskCreatePinnedToCore(samplerTask, "volts", 3072, nullptr, 2, nullptr, 0);

  readBatteries();
  if (now() >= rtcNextSample) {
    controlStep();  // sets the interval that matches the battery level
    takeSample();
    rtcNextSample = now() + proto.outputs.sensor_interval_s;
    static const uint32_t SAVE_EVERY = 36;
    if (proto.latest.seq % SAVE_EVERY == 0) {  // survive a full power loss
      prefs.putUInt("seq", store.next());
      prefs.putFloat("soc_a", soc[0].soc);
      prefs.putFloat("soc_b", soc[1].soc);
      prefs.putBytes("smart", &smart.state(), sizeof(bs::Smart::State));
    }
  }
  controlStep();
  startWeighing();  // finished during the Bluetooth window

  // Short Bluetooth window on every wake-up; stay awake while somebody is using it.
  startBle();
  uint32_t opened = millis();
  bool piUartOpen = false;
  uint32_t lastTick = millis();
  uint32_t lastWeigh = millis();
  uint32_t lastSave = millis();
  while (true) {
    finishWeighing();
    drainReadings();
    if (trace.open() && millis() - lastSave >= TRACE_SAVE_MS) {
      lastSave = millis();
      saveTrace();  // so a brown-out still leaves the minimum behind
    }
    if (millis() - lastWeigh >= static_cast<uint32_t>(ctl.cfg.ble_period_s) * 1000) {
      lastWeigh = millis();
      startWeighing();  // while awake for longer than one wake-up
    }
    if (piPower.powered() && !piUartOpen) {
      piSerial.begin(115200, SERIAL_8N1, PIN_PI_RX, PIN_PI_TX);
      piUartOpen = true;
    } else if (!piPower.powered() && piUartOpen) {
      piSerial.end();  // never back-feed an unpowered Pi
      pinMode(PIN_PI_TX, INPUT);
      pinMode(PIN_PI_RX, INPUT);
      piUartOpen = false;
    }
    serveLinks();
    if (millis() - lastTick >= 1000) {
      lastTick = millis();
      readBatteries();
      if (now() >= rtcNextSample) {
        takeSample();
        rtcNextSample = now() + proto.outputs.sensor_interval_s;
      }
      controlStep();
    }
    bool counting = proto.outputs.counter;
    if (counting) {  // pulse the emitters, sample both receivers
      digitalWrite(PIN_BEAM_LED, HIGH);
      delayMicroseconds(150);
      beams.update(digitalRead(PIN_BEAM_OUTER), digitalRead(PIN_BEAM_INNER));  // high = blocked
      digitalWrite(PIN_BEAM_LED, LOW);
    }
    if (bleConnected && millis() - bleLastActivity > BLE_IDLE_TIMEOUT_S * 1000)
      NimBLEDevice::getServer()->disconnect(0);
    bool window = millis() - opened < static_cast<uint32_t>(ctl.cfg.ble_window_s) * 1000;
    if (!window && !bleConnected && !piPower.powered() && !counting && !scaleStarted) break;
    if (!window && !bleConnected && counting && !NimBLEDevice::getAdvertising()->isAdvertising() &&
        millis() % (ctl.cfg.ble_period_s * 1000UL) < 20)
      opened = millis(), NimBLEDevice::getAdvertising()->start();
    if (!window && !bleConnected && piPower.powered() &&
        !NimBLEDevice::getAdvertising()->isAdvertising())
      NimBLEDevice::getAdvertising()->start();  // the Pi is up anyway: stay reachable
    delay(counting ? 4 : 20);
  }
  goToSleep();
}

void loop() {}
