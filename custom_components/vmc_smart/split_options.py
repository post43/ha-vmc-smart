"""Optional per-profile split settings, independent from HVAC power and setpoint."""
import asyncio
import re
from time import monotonic

FIELDS = {"fan_mode": "Ventola", "swing_mode": "Alette verticali",
          "swing_horizontal_mode": "Alette orizzontali", "preset_mode": "Preset"}
AUX = {"health": "Health", "healthy": "Health", "salute": "Health", "eco": "Eco",
       "display": "Display", "buzzer": "Segnale acustico", "beep": "Segnale acustico",
       "ionizer": "Ionizzatore", "ioniser": "Ionizzatore", "ionizzatore": "Ionizzatore",
       "turbo": "Turbo", "silent": "Silenzioso", "quiet": "Silenzioso",
       "sleep": "Sleep", "mute": "Mute", "light": "Luce", "led": "LED",
       "vertical": "Alette verticali", "horizontal": "Alette orizzontali"}


def available(hass, eid):
    state = hass.states.get(eid) if eid else None
    if not state or state.state in ("unknown", "unavailable"):
        return {}
    result = {}
    for key, label in FIELDS.items():
        modes = state.attributes.get(key+"s")
        if isinstance(modes, (tuple, list)) and modes:
            result[key] = dict(label=label, choices=list(modes))
    from homeassistant.helpers import entity_registry as er
    registry = er.async_get(hass)
    base = registry.async_get(eid)
    if base and base.device_id:
        for item in er.async_entries_for_device(registry, base.device_id):
            domain = item.entity_id.partition(".")[0]
            if domain not in ("select", "switch") or item.platform != base.platform or item.config_entry_id != base.config_entry_id or item.entity_category == "diagnostic":
                continue
            identity = " ".join((item.translation_key or "", item.original_name or "", item.entity_id))
            words = re.findall("[a-z]+", re.sub("([a-z])([A-Z])",r"\1 \2",identity).lower())
            label = next((v for k,v in AUX.items() if k in words), None)
            obj = hass.states.get(item.entity_id)
            if not label or not obj or obj.state in ("unknown", "unavailable"):
                continue
            choices = ["on", "off"] if domain == "switch" else obj.attributes.get("options")
            if choices:
                result[item.entity_id] = dict(label=label, choices=list(choices))
    return result


def view(unit, vmc):
    DOMAIN = "vmc_smart" if vmc else "clima_smart"
    if vmc:
        eid = unit.entry.options.get("split")
        cfg = unit.profiles.cfg
        profiles = {"*":"VMC · predefinito", **{x["id"]:x["name"] for x in cfg["items"]}}
        active = cfg.get("active") or "*"
        data = unit.p
    else:
        from .engine import PROFILES
        eid = unit.d["split"]
        profiles = {k:k for k in (*PROFILES,"Caldo","Freddo")}
        active = unit.mode
        data = unit.model.data
    saved = data.get("split_options", {})
    if saved.get("split") != eid:
        saved = {}
    return dict(domain=DOMAIN, entry_id=unit.entry.entry_id, split=eid, profiles=profiles,
                active=active, revision=saved.get("revision",0), values=saved.get("values",{}),
                fields=available(unit.hass,eid), note=getattr(unit,"options_note",""))


def register(hass, domain, cls):
    import voluptuous as vol
    from homeassistant.exceptions import HomeAssistantError
    from homeassistant.helpers.service import async_register_admin_service
    vmc = domain == "vmc_smart"

    async def save(call):
        d = call.data
        entry = hass.config_entries.async_get_entry(d["entry_id"])
        unit = getattr(entry,"runtime_data",None)
        if not isinstance(unit, cls) or (vmc and unit.single):
            raise HomeAssistantError("Zona non disponibile")
        async with (unit.lock if vmc else hass.data[domain]["lock"]):
            if (unit.closed if vmc else unit not in hass.data[domain]["zones"]):
                raise HomeAssistantError("Zona non disponibile")
            snap = view(unit,vmc)
            key, opts = d["profile"], d["options"]
            if d["split"] != snap["split"] or key not in snap["profiles"] or d["revision"] != snap["revision"]:
                raise HomeAssistantError("Profilo aggiornato, riapri le opzioni")
            for k,v in opts.items():
                if not isinstance(v,str) or v not in snap["fields"].get(k,{}).get("choices",[]):
                    raise HomeAssistantError("Opzione non disponibile")
            values = {k:v for k,v in snap["values"].items() if k in snap["profiles"] and k != key}
            if opts or (vmc and key != "*" and not d.get("inherit")):
                values[key] = dict(opts)
            data = unit.p if vmc else unit.model.data
            config = dict(split=d["split"],revision=d["revision"]+1,values=values)
            await unit.store.async_save(dict(data,split_options=config))
            data["split_options"] = config
            if vmc:
                for entity in tuple(unit.entities):
                    if getattr(entity,"key",None)=="ac_status":
                        entity.async_write_ha_state()
            else:
                for write in list(unit.listeners):
                    write()

    async_register_admin_service(hass,domain,"split_options",save,vol.Schema({
        vol.Required("entry_id"):str,vol.Required("split"):str,vol.Required("revision"):int,
        vol.Required("profile"):str,vol.Required("options"):dict,vol.Optional("inherit"):bool}))


def reset_cycle(unit):
    unit.options_cycle = None
    unit.options_note = ""


async def apply(unit, eid, mode, profile, config, allowed):
    """One change per tick. Never force previously sent settings over manual edits."""
    if config.get("split") != eid or mode not in ("heat","cool") or not allowed():
        reset_cycle(unit)
        return
    values = config.get("values",{})
    desired = values.get(profile,values.get("*",{}))
    cycle = (eid,mode,profile,tuple(sorted(desired.items())))
    if getattr(unit,"options_cycle",None) != cycle:
        unit.options_cycle = cycle
        unit.options_pending = dict(desired)
        unit.options_note = ""
        unit.options_deadline = monotonic()+180
    pending = unit.options_pending
    if not pending:
        return
    try:
        fields = available(unit.hass,eid)
        for k,v in list(pending.items()):
            if v not in fields.get(k,{}).get("choices",[]):
                if monotonic()>unit.options_deadline:
                    del pending[k]
                    unit.options_note = "Opzione non disponibile · "+k
                continue
            state = unit.hass.states.get(eid)
            if not state or state.state != mode or not allowed():
                return
            del pending[k]
            if k in FIELDS:
                if state.attributes.get(k)==v:
                    continue
                domain, service, args = "climate","set_"+k,{"entity_id":eid,k:v}
            else:
                if unit.hass.states.get(k).state==v:
                    continue
                domain = k.split(".")[0]
                service = "turn_"+v if domain=="switch" else "select_option"
                args = {"entity_id":k}
                if domain=="select":
                    args["option"]=v
            await asyncio.wait_for(unit.hass.services.async_call(domain,service,args,blocking=True),8)
            return
    except Exception:
        unit.options_note = "Errore opzioni split · verifica dispositivo"
