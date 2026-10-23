# Trading UI Layer

Flask based read-only UI layer for trading system dashboards.

Design goals:

- UI code is separated from collector/execution core services.
- HTML lives in `templates/`.
- CSS and JavaScript live in `static/`.
- Existing services remain read-only upstreams.
- A future redesign can replace templates/static files without touching execution or collector logic.

Default port:

```text
8740
```

Pages:

```text
/
/collector
/execution
```

Upstreams can be changed with environment variables:

```text
COLLECTOR_API_URL=http://127.0.0.1:8000
EXECUTION_V3_API_URL=http://127.0.0.1:8733
SHADOW_DASHBOARD_URL=http://127.0.0.1:8721
UI_HOST=0.0.0.0
UI_PORT=8740
```
