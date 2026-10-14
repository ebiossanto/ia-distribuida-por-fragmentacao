# NCAP P2.1 - API operacional

O endpoint `GET /metrics` expõe métricas no formato textual Prometheus, incluindo gauges de snapshots, itens e bytes ativos; contadores persistentes; limites configurados; e razões de utilização. O tipo de conteúdo é `text/plain; version=0.0.4`.

O endpoint `GET /health` retorna JSON com níveis `HEALTHY`, `DEGRADED` e `CRITICAL`. Por padrão, utilização abaixo de 70% é saudável, a partir de 70% é degradada e a partir de 90% é crítica. Rejeições ou descarte por pressão degradam o componente mesmo quando o uso atual já caiu. `CRITICAL` retorna HTTP 503; os demais níveis retornam HTTP 200.

Exemplo:

```python
serve_operational_api(store, limits, host="127.0.0.1", port=9108)
```
