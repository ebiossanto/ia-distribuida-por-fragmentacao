# NCAP 0.2 - Especificação experimental

## Envelope obrigatório

Campos: `version`, `message_id`, `message_type`, `source`, `destination`, `created_at`, `expires_at`, `hop_count`, `max_hops`, `correlation_id`, `content_type`, `payload` e `auth`.

## Autenticação

```json
{
  "auth": {
    "algorithm": "HMAC-SHA256",
    "key_id": "lab-key-1",
    "signature": "64 caracteres hexadecimais"
  }
}
```

A assinatura é calculada sobre JSON UTF-8, com chaves ordenadas, separadores compactos e sem o campo `auth`.

## ACK

```json
{
  "message_type": "ACK",
  "payload": {
    "acknowledged_message_id": "msg-...",
    "status": "RECEIVED"
  }
}
```

O ACK deve ser autenticado, correlacionado com a tarefa e enviado ao remetente do salto atual.

## Retransmissão

- prazo inicial: 50 ms no simulador;
- máximo: 3 retransmissões;
- preservar `message_id` e `correlation_id`;
- remover a pendência quando chegar ACK válido;
- registrar `DELIVERY_FAILED` após esgotar tentativas.

## Partições

Uma partição é uma regra explícita do simulador que descarta tráfego entre duas células. A cura remove a regra. Tarefas pendentes podem ser recuperadas por retransmissão, desde que o limite de tentativas ainda não tenha sido esgotado.
