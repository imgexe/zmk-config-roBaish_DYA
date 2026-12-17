from pathlib import Path
import subprocess
p = Path(subprocess.check_output(["west", "list", "zmk", "-f", "{abspath}"], text=True).strip()) / "app/src/main.c"
s = p.read_text()
old = "    settings_load();"
new = '    int behavior_ret = settings_load_subtree("behavior");\n    LOG_INF("BEHAVIOR preload ret=%d", behavior_ret);\n    settings_load();'
if s.count(old) != 1:
    raise RuntimeError("Unexpected ZMK settings initialization")
p.write_text(s.replace(old, new, 1))

p = p.parent / "split/bluetooth/central.c"
s = p.read_text()
old = 'static void split_central_disconnected(struct bt_conn *conn, uint8_t reason) {\n    char addr'
new = 'static void split_central_disconnected(struct bt_conn *conn, uint8_t reason) {\n    if (peripheral_slot_index_for_conn(conn) < 0) {\n        return;\n    }\n    char addr'
if s.count(old) != 1:
    raise RuntimeError("Unexpected split disconnect handler")
p.write_text(s.replace(old, new, 1))

# Runtime-only combos must leave a reusable hole. Built-in defaults need a
# disabled override, otherwise clearing their record reactivates the default.
root = Path(subprocess.check_output(
    ["west", "list", "zmk-feature-runtime-combo", "-f", "{abspath}"], text=True
).strip())
p = root / "src/runtime_combo/runtime_combo.c"
s = p.read_text()
old = """    combo.enabled = false;
    return zmk_runtime_combo_write(index, &combo, persist);"""
new = """    if (zmk_runtime_combo_has_default(index)) {
        combo.enabled = false;
        return zmk_runtime_combo_write(index, &combo, persist);
    }

    const struct zmk_custom_setting *slot = combo_setting(index);
    if (!slot) {
        return -ENOENT;
    }
    const enum zmk_custom_setting_write_mode mode = persist ? ZMK_CUSTOM_SETTING_WRITE_MODE_PERSIST
                             : ZMK_CUSTOM_SETTING_WRITE_MODE_MEMORY;
    ret = zmk_custom_setting_write_array_element(
        slot, &RUNTIME_COMBO_EMPTY_BYTES,
        MAX(zmk_custom_setting_array_size(slot), index + 1), mode);
    runtime_combo_cache_rebuild_slot(index);
    if (ret < 0) {
        return ret;
    }
    /* Array views can be recycled on subsequent lookups. */
    const struct zmk_custom_setting *name = name_setting(index);
    if (!name) {
        return -ENOENT;
    }
    return zmk_custom_setting_write_array_element(
        name, &ZMK_CUSTOM_SETTING_VALUE_STRING(""),
        MAX(zmk_custom_setting_array_size(name), index + 1), mode);"""
if s.count(old) != 1:
    raise RuntimeError("Unexpected runtime combo delete handler")
# Empty records decode successfully upstream. Report them as absent after
# default fallback so both the cache and list_combos skip these indices.
s = s.replace(old, new, 1)
old = """    }
    ret = packed_to_combo(&value, combo);"""
if s.count(old) != 1:
    raise RuntimeError("Unexpected runtime combo decoder")
p.write_text(s.replace(old, "        return -ENOENT;\n" + old, 1))
