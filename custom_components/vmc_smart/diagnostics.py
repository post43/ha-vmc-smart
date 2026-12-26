async def async_get_config_entry_diagnostics(hass, entry):
    h = entry.runtime_data
    return {
        "status": h.values.get("status"),
        "calibrated": h.values.get("calibration"),
        "mode": h.p["mode"],
        "retries": h.misses,
    }
