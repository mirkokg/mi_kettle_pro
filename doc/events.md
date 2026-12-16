# Events and connection sensor

This page defines the integration's event entities and its connection sensor:
when each event fires, which attributes it carries, and how to use it in
automations.

Everything is derived from the kettle's **AA02 status notifications** (byte 0 =
status, temperature). No extra BLE traffic is needed.

## Entities

| Entity | Type | Example entity id |
|---|---|---|
| Heating cycle | `event` | `event.mi_kettle_pro_heating_cycle` |
| Connection | `event` | `event.mi_kettle_pro_connection` |
| Fault event | `event` | `event.mi_kettle_pro_fault_event` |
| Connected | `binary_sensor` (connectivity, diagnostic) | `binary_sensor.mi_kettle_pro_connected` |

Your entity ids depend on the device name.

## Status codes used

| AA02 status | Name | Counts as |
|---|---|---|
| 0 | idle | not heating |
| 1 | heating | **heating** |
| 2 | boiling | **heating** |
| 3 | keeping_warm | not heating |
| 4 | cooling_down | not heating (only happens after a boil) |
| 5 | sensor_fault | not heating |

## Heating cycle event

### Event types

| Event type | Fires when | Attributes |
|---|---|---|
| `heating_started` | Status changes from a known non-heating state (0/3/4/5) to heating (1/2). Triggered by the button or remotely. | `temperature` |
| `boil_finished` | Heating ends, and either the peak temperature was ≥ 95 °C or the kettle went straight to cooling-down (4). The firmware cuts off at 99–100 °C; the 95 °C margin covers sensor lag. | `temperature`, `peak_temperature` |
| `target_reached` | Heating ends below 95 °C and the kettle is now keeping warm (3). It was heated to a lower keep-warm target. | `temperature`, `peak_temperature` |
| `stopped` | Heating ends below 95 °C without keep-warm, e.g. cancelled with the button (second press) or a sensor fault (5). | `temperature`, `peak_temperature` |

The attributes are:
- `temperature`: the water temperature (°C) in the status that triggered the event.
- `peak_temperature`: the highest temperature seen during this heating cycle (°C).

### Rules
- **One cycle gives one end event:** `boil_finished`, `target_reached` or `stopped`.
- **A disconnect resets the tracking.** The handle board is powered by the base, so lifting the kettle drops the BLE link. No end event fires for a cycle that was interrupted by a disconnect, which avoids a late `stopped` after the kettle is put back.
- **No event fires on the first status after (re)connect.** If the kettle is already heating at that point, `heating_started` is skipped, because we can't tell when heating began. The end event still fires normally when heating ends.
- **The entity stays available while the kettle is disconnected**, so the last event and its time are kept.
- Duplicate notifications don't cause duplicate events, because only *transitions* fire.

### Typical sequences

| What happens | Events |
|---|---|
| Boil | `heating_started` → `boil_finished` |
| Boil, then keep warm (boil_then_warm) | `heating_started` → `boil_finished` |
| Heat to 60 °C and keep warm | `heating_started` → `target_reached` |
| Press boil, then press again to cancel | `heating_started` → `stopped` |
| Lift the kettle mid-heat, put it back later | `heating_started` (no end event) |
| HA connects while the kettle is keeping warm | none |

## Connection event

| Event type | Fires when |
|---|---|
| `connected` | the link comes up and the mible login succeeds |
| `disconnected` | a working connection is lost |

- No event fires for the first state seen after HA starts or the integration reloads.
- It carries the same information as the **Connected** binary sensor. Use the event for a one-shot reaction, and the sensor when you need a state or `for:`.
- The same caveat applies: the event can't tell a lifted kettle from a power cut, range or another client.

## Fault event

The kettle reports a fault code in AA02 byte 3. It is decoded the same way as the **Fault** sensor:

| Code | `error` |
|---|---|
| 0 | `none` |
| 1 | `heating` (heating fault) |
| 2 | `sensor` (sensor fault) |
| 4 | `dry_boil` (boiled dry / no water) |
| other | `unknown` |

| Event type | Fires when | Attributes |
|---|---|---|
| `fault` | the code changes to a non-zero value (or to a different fault) | `error`, `raw_code`, `temperature` |
| `fault_cleared` | the code returns to 0 | `error`, `raw_code`, `temperature` |

- It fires only on a change seen during a connection. A fault already present in the first status after (re)connect doesn't fire, so reconnects can't spam. The **Fault** sensor shows the current state, so also trigger on the sensor if you need that case.
- The firmware also sounds a 4 s alarm for faults. Patched firmware never mutes it.

## Connected binary sensor

- **On:** the BLE link is up **and** the mible login succeeded. The integration can read status and send commands.
- **Off:** no usable connection. All other kettle entities are unavailable.
- It is always available itself, so its history shows every drop.

A disconnect can mean **any** of these, and the sensor does not try to tell them apart:
- the kettle was lifted (the handle board loses power)
- the base lost power
- out of range, or the Bluetooth adapter/proxy is busy
- another client (e.g. the Mi Home app) took the connection

Use `for:` in automations to ignore short reconnects.

## Automation examples

### Notification when the water has boiled
```yaml
automation:
  - alias: Kettle boiled
    triggers:
      - trigger: state
        entity_id: event.mi_kettle_pro_heating_cycle
    conditions:
      - condition: template
        value_template: "{{ trigger.to_state.attributes.event_type == 'boil_finished' }}"
    actions:
      - action: notify.mobile_app_your_phone
        data:
          message: "Water boiled ({{ trigger.to_state.attributes.peak_temperature }} °C)"
```

### React to every event type
```yaml
automation:
  - alias: Kettle events
    triggers:
      - trigger: state
        entity_id: event.mi_kettle_pro_heating_cycle
    actions:
      - choose:
          - conditions: "{{ trigger.to_state.attributes.event_type == 'heating_started' }}"
            sequence:
              - action: logbook.log
                data: {name: Kettle, message: "started heating"}
          - conditions: "{{ trigger.to_state.attributes.event_type == 'target_reached' }}"
            sequence:
              - action: notify.mobile_app_your_phone
                data:
                  message: "Water is at {{ trigger.to_state.attributes.temperature }} °C"
```

### Fault alert
```yaml
automation:
  - alias: Kettle fault
    triggers:
      - trigger: state
        entity_id: event.mi_kettle_pro_fault_event
    conditions:
      - condition: template
        value_template: "{{ trigger.to_state.attributes.event_type == 'fault' }}"
    actions:
      - action: notify.mobile_app_your_phone
        data:
          title: "Kettle fault"
          message: "{{ trigger.to_state.attributes.error }} at {{ trigger.to_state.attributes.temperature }} °C"
```

### Kettle unreachable for 10 minutes
```yaml
automation:
  - alias: Kettle offline
    triggers:
      - trigger: state
        entity_id: binary_sensor.mi_kettle_pro_connected
        to: "off"
        for: "00:10:00"
    actions:
      - action: notify.mobile_app_your_phone
        data:
          message: "Kettle has been disconnected for 10 minutes"
```

> An event entity's state is the time of the last event. Trigger on any state
> change and filter on the `event_type` attribute, as shown above. Don't use
> `to:` with an event type.
