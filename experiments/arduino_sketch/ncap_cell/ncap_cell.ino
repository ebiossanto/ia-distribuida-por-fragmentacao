/*
 * NCAP - firmware da celula (build somente-placa).
 *
 * Placa sem sensores externos. O que existe de REAL aqui:
 * - LED embarcado no pino 13 (atuador real, com estado do pino lido de volta)
 * - telemetria real da placa: uptime, RAM livre e Vcc (bandgap interno 1.1V)
 *
 * Protocolo: linhas JSON a 9600 baud, uma resposta por comando.
 * Host -> placa:
 *   {"cmd":"status"}
 *   {"cmd":"read_all"}
 *   {"cmd":"read_sensor","sensor":"temperature"}       -> ok:false (sem sensor)
 *   {"cmd":"actuate","device":"led","led_id":1,"state":"on"|"off"}
 *   {"cmd":"actuate","device":"relay","channel":1,...} -> ok:false (sem rele)
 * Placa -> host:
 *   JSON por linha com "ok":true|false. Nada periodico: tudo sob demanda,
 *   para nao poluir o buffer do protocolo req/resposta.
 */

#include <Arduino.h>

static const uint8_t LED_PIN = 13;
static char lineBuf[160];
static uint8_t lineLen = 0;

/* ---------- telemetria real da placa ---------- */

static unsigned long readVccMilliVolts() {
#if defined(__AVR_ATmega328P__) || defined(__AVR_ATmega168__)
  /* Mede a propria Vcc usando a referencia interna de 1.1 V (canal A0).
   * Requer A0 livre - valido porque esta build e somente-placa. */
  ADMUX = _BV(REFS0) | _BV(MUX3) | _BV(MUX2) | _BV(MUX1);
  delay(2);
  ADCSRA |= _BV(ADSC);
  while (bit_is_set(ADCSRA, ADSC)) { }
  uint8_t low = ADCL;
  uint8_t high = ADCH;
  long result = (high << 8) | low;
  if (result == 0) return 0;
  return (unsigned long)(1125300L / result);
#else
  return 0;
#endif
}

static int freeRamBytes() {
  extern int __heap_start, *__brkval;
  int marker;
  return (int)&marker - (__brkval == 0 ? (int)&__heap_start : (int)__brkval);
}

static void printStatusJson() {
  Serial.print(F("{\"ok\":true,\"uptime_ms\":"));
  Serial.print(millis());
  Serial.print(F(",\"free_ram\":"));
  Serial.print(freeRamBytes());
  Serial.print(F(",\"vcc_mv\":"));
  Serial.print(readVccMilliVolts());
  Serial.print(F(",\"led_pin\":"));
  Serial.print(LED_PIN);
  Serial.print(F(",\"led_state\":\""));
  Serial.print(digitalRead(LED_PIN) ? "on" : "off");
  Serial.println(F("\"}"));
}

/* ---------- parsing minimal de JSON ---------- */

/* Extrai o valor de "key":"value" (entre aspas) ou "key":numero. */
static bool jsonGetString(const char *json, const char *key, char *out, size_t outLen) {
  char pattern[24];
  snprintf(pattern, sizeof(pattern), "\"%s\":\"", key);
  const char *p = strstr(json, pattern);
  if (p) {
    p += strlen(pattern);
    size_t i = 0;
    while (*p && *p != '"' && i + 1 < outLen) out[i++] = *p++;
    out[i] = '\0';
    return i > 0;
  }
  snprintf(pattern, sizeof(pattern), "\"%s\":", key);
  p = strstr(json, pattern);
  if (p) {
    p += strlen(pattern);
    while (*p == ' ') p++;  /* tolera "key": value (espaco pos dois-pontos) */
    size_t i = 0;
    while (*p && *p != ',' && *p != '}' && i + 1 < outLen) out[i++] = *p++;
    while (i > 0 && out[i - 1] == ' ') i--;  /* remove espaco final */
    out[i] = '\0';
    return i > 0;
  }
  return false;
}

/* ---------- despacho de comandos ---------- */

static void handleLine(char *line) {
  char cmd[24] = "";
  if (!jsonGetString(line, "cmd", cmd, sizeof(cmd))) {
    Serial.println(F("{\"ok\":false,\"error\":\"missing cmd\"}"));
    return;
  }

  if (strcmp(cmd, "status") == 0) {
    printStatusJson();
    return;
  }

  if (strcmp(cmd, "read_all") == 0) {
    Serial.print(F("{\"ok\":true,\"system\":{\"uptime_ms\":"));
    Serial.print(millis());
    Serial.print(F(",\"free_ram\":"));
    Serial.print(freeRamBytes());
    Serial.print(F(",\"vcc_mv\":"));
    Serial.print(readVccMilliVolts());
    Serial.println(F("}}"));
    return;
  }

  if (strcmp(cmd, "read_sensor") == 0) {
    char sensor[24] = "";
    jsonGetString(line, "sensor", sensor, sizeof(sensor));
    /* Sem sensores na placa: resposta honesta, sem inventar valor. */
    Serial.print(F("{\"ok\":false,\"sensor\":\""));
    Serial.print(sensor[0] ? sensor : "unknown");
    Serial.println(F("\",\"error\":\"no sensor on this board\"}"));
    return;
  }

  if (strcmp(cmd, "actuate") == 0) {
    char device[16] = "";
    jsonGetString(line, "device", device, sizeof(device));
    char state[8] = "";
    jsonGetString(line, "state", state, sizeof(state));

    if (strcmp(device, "led") == 0) {
      bool on = (strcmp(state, "on") == 0);
      digitalWrite(LED_PIN, on ? HIGH : LOW);
      /* confirma com o estado FISICO do pino, lido de volta */
      Serial.print(F("{\"ok\":true,\"device\":\"led\",\"led_id\":1,\"pin\":"));
      Serial.print(LED_PIN);
      Serial.print(F(",\"state\":\""));
      Serial.print(on ? "on" : "off");
      Serial.print(F("\",\"pin_state\":\""));
      Serial.print(digitalRead(LED_PIN) ? "HIGH" : "LOW");
      Serial.println(F("\"}"));
      return;
    }

    Serial.print(F("{\"ok\":false,\"device\":\""));
    Serial.print(device[0] ? device : "unknown");
    Serial.println(F("\",\"error\":\"no such actuator on this board\"}"));
    return;
  }

  Serial.println(F("{\"ok\":false,\"error\":\"unknown cmd\"}"));
}

/* ---------- ciclo de vida ---------- */

void setup() {
  pinMode(LED_PIN, OUTPUT);
  digitalWrite(LED_PIN, LOW);
  Serial.begin(9600);
  Serial.println(F("{\"ok\":true,\"boot\":\"ncap-cell\",\"proto\":1}"));
}

void loop() {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\n' || c == '\r') {
      if (lineLen > 0) {
        lineBuf[lineLen] = '\0';
        handleLine(lineBuf);
        lineLen = 0;
      }
    } else if (lineLen + 1 < sizeof(lineBuf)) {
      lineBuf[lineLen++] = c;
    }
  }
}
