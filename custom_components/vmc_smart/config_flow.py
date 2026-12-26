import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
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

    async def async_step_reconfigure(self, user_input=None):
        entry = self._get_reconfigure_entry()
        kind = "extract" if entry.data.get("extract_only") else "dual"
        return self._form(kind, user_input, entry)

    def _form(self, kind, user_input, entry=None):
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
                if entry is None or e.entry_id != entry.entry_id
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
                if not error and entry is not None:
                    changes = {k: u[k] for k in fields if u[k] != entry.data.get(k)}
                    if not changes:
                        return self.async_abort(reason="unchanged")
                    changes["binding_revision"] = (
                        entry.data.get("binding_revision", 0) + 1
                    )
                    return self.async_update_reload_and_abort(
                        entry, data_updates=changes
                    )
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
        if entry is not None:
            schema = {}
        for k, v in fields.items():
            schema[vol.Required(k)] = selector.EntitySelector(
                selector.EntitySelectorConfig(domain=v)
            )
        return self.async_show_form(
            step_id="reconfigure" if entry is not None else kind,
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(schema),
                user_input or (dict(entry.data) if entry is not None else {}),
            ),
            errors=error,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return SmartOptions()


class SmartOptions(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        opts = self.config_entry.options
        error = {}
        if user_input is not None:
            selected = user_input.get("split")
            if selected and any(
                e.entry_id != self.config_entry.entry_id
                and e.options.get("split") == selected
                for e in self.hass.config_entries.async_entries("vmc_smart")
            ):
                return self.async_abort(reason="split_used")
            dest = user_input.get("phone", "none").strip().removeprefix("notify.")
            if dest == "none" or (
                dest.startswith("mobile_app_")
                and self.hass.services.has_service("notify", dest)
            ):
                user_input["phone"] = dest
                return self.async_create_entry(title="", data=user_input)
            error["base"] = "phone"

        schema = {}
        fields = [
            ("climates", "climate", True),
            ("occupancy", "binary_sensor", True),
            ("carbon", "sensor", False),
            ("meters", "sensor", True),
        ]
        if self.config_entry.data.get("extract_only"):
            fields.append(("inlet", "sensor", False))
        else:
            fields.append(("split", "climate", False))
        for key, domain, multi in fields:
            schema[vol.Optional(key)] = selector.EntitySelector(
                selector.EntitySelectorConfig(domain=domain, multiple=multi)
            )
        for key, lo, hi, default in (
            ("hold", 1, 180, 10),
            ("threshold", 500, 5000, 1000),
            ("clean_hours", 0, 50000, 0),
            ("filter_hours", 0, 50000, 0),
        ):
            schema[vol.Required(key, default=opts.get(key, default))] = (
                selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=lo, max=hi, step=1, mode=selector.NumberSelectorMode.BOX
                    )
                )
            )
        for key, default in (("local", True), ("economy", False)):
            schema[vol.Required(key, default=opts.get(key, default))] = bool
        phones = sorted(
            k
            for k in getattr(self.hass.services, "async_services", dict)().get(
                "notify", {}
            )
            if k.startswith("mobile_app_")
        )
        current = opts.get("phone", "none")
        if current != "none" and current not in phones:
            phones.append(current)
        schema[vol.Required("phone", default=current)] = selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=["none"] + phones,
                custom_value=True,
                mode=selector.SelectSelectorMode.DROPDOWN,
            )
        )
        return self.async_show_form(
            step_id="init",
            errors=error,
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(schema), user_input or dict(opts)
            ),
        )
