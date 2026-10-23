from __future__ import annotations

PUBLIC_ENDPOINTS = {
    "time": ("GET", "/fapi/v1/time"),
    "exchange_info": ("GET", "/fapi/v1/exchangeInfo"),
    "ticker_price": ("GET", "/fapi/v1/ticker/price"),
    "premium_index": ("GET", "/fapi/v1/premiumIndex"),
}

SIGNED_READ_ENDPOINTS = {
    "account_v2": ("GET", "/fapi/v2/account"),
    "account_v3": ("GET", "/fapi/v3/account"),
    "balance_v2": ("GET", "/fapi/v2/balance"),
    "balance_v3": ("GET", "/fapi/v3/balance"),
    "position_risk_v2": ("GET", "/fapi/v2/positionRisk"),
    "position_risk_v3": ("GET", "/fapi/v3/positionRisk"),
    "open_orders": ("GET", "/fapi/v1/openOrders"),
    "open_algo_orders": ("GET", "/fapi/v1/openAlgoOrders"),
    "all_algo_orders": ("GET", "/fapi/v1/allAlgoOrders"),
    "user_trades": ("GET", "/fapi/v1/userTrades"),
}

SIGNED_WRITE_ENDPOINTS = {
    "new_order": ("POST", "/fapi/v1/order"),
    "new_algo_order": ("POST", "/fapi/v1/algoOrder"),
    "cancel_order": ("DELETE", "/fapi/v1/order"),
    "cancel_algo_order": ("DELETE", "/fapi/v1/algoOrder"),
    "cancel_algo_open_orders": ("DELETE", "/fapi/v1/algoOpenOrders"),
    "set_margin_type": ("POST", "/fapi/v1/marginType"),
    "set_leverage": ("POST", "/fapi/v1/leverage"),
    "position_margin": ("POST", "/fapi/v1/positionMargin"),
}
