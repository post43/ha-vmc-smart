import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import selector

from .engine import NUM

FIELDS = {
    f"{kind}{j}": domain
    for j in (0, 1)
    for kind, domain in (
        ("fan", "fan"),
        ("speed", "number"),
        ("preset", "select"),
        ("t", "sensor"),
        ("h", "sensor"),
    )
}


class Flow(config_entries.ConfigFlow, domain="vmc_smart"):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        return self.async_show_menu(step_id="user", menu_options=["dual", "extract"])

    async def async_step_dual(self, user_input=None):
        return self._form("dual", user_input)

    async def async_step_extract(self, user_input=None):
        return self._form("extract", user_input)

    def _form(self, kind, user_input):
        single = kind == "extract"
        fields = {k: v for k, v in FIELDS.items() if not single or k.endswith("0")}
        error = {}
        if user_input:
            u = user_input
            ids = {u[k] for k in fields}
            if len(ids) != len(fields):
                error["base"] = "duplicate"
            elif any(
                ids.intersection(e.data.get(k) for k in FIELDS if FIELDS[k] != "sensor")
                for e in self._async_current_entries()
            ):
                error["base"] = "used"
            else:
                for j in range(1 if single else 2):
                    speed = self.hass.states.get(u[f"speed{j}"])
                    preset = self.hass.states.get(u[f"preset{j}"])
                    if (
                        not speed
                        or not preset
                        or not {"ON", "OFF"}.issubset(
                            preset.attributes.get("options", [])
                        )
                        or speed.attributes.get("step") != 1
                        or speed.attributes.get("min", 2) > 1
                        or speed.attributes.get("max") != 10
                    ):
                        error["base"] = "unsupported"
                if not error:
                    return self.async_create_entry(
                        title=u["name"], data={**u, "extract_only": single}
                    )
        schema = {vol.Required("name", default="Estrattore" if single else "VMC"): str}
        for k in () if single else ("volume", "flow", "ach"):
            _, lo, hi, step, d, unit = NUM[k]
            schema[vol.Required(k, default=d)] = selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=lo,
                    max=hi,
                    step=step,
                    mode=selector.NumberSelectorMode.BOX,
                    unit_of_measurement=unit,
                )
            )
        for k, v in fields.items():
            schema[vol.Required(k)] = selector.EntitySelector(
                selector.EntitySelectorConfig(domain=v)
            )
        return self.async_show_form(
            step_id=kind,
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(schema), user_input or {}
            ),
            errors=error,
        )
