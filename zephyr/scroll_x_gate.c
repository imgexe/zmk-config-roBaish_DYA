#define DT_DRV_COMPAT zmk_input_processor_scroll_x_gate
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <drivers/input_processor.h>
#include <zephyr/dt-bindings/input/input-event-codes.h>

#if DT_HAS_COMPAT_STATUS_OKAY(DT_DRV_COMPAT)
static int gate(const struct device *dev, struct input_event *event,
                uint32_t p1, uint32_t p2, struct zmk_input_processor_state *state) {
    ARG_UNUSED(dev);
    ARG_UNUSED(p1);
    ARG_UNUSED(p2);
    ARG_UNUSED(state);
    // Keep sync even when the last event of a frame is noisy X.
    if (event->type == INPUT_EV_REL && event->code == INPUT_REL_X &&
        event->value >= -1 && event->value <= 1) {
        event->value = 0;
    }
    return ZMK_INPUT_PROC_CONTINUE;
}
static struct zmk_input_processor_driver_api gate_api = {.handle_event = gate};
DEVICE_DT_INST_DEFINE(0, NULL, NULL, NULL, NULL, POST_KERNEL,
                      CONFIG_KERNEL_INIT_PRIORITY_DEFAULT, &gate_api);
#endif
