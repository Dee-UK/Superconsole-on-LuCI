/* SPDX-License-Identifier: GPL-2.0-only */
/* Optional native frontend; media I/O belongs to a separately qualified backend. */
#include <linux/capability.h>
#include <linux/device.h>
#include <linux/err.h>
#include <linux/init.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/nvmem-provider.h>
#include <linux/of.h>
#include <linux/slab.h>
#include <linux/vmalloc.h>
#include "control.h"
#include "native-nvmem.h"

struct sc_ab0_nvmem {
	struct device provider;
	struct nvmem_device *nvmem;
	struct mutex lock;
	bool stopped;
	struct sc_ab0_geometry geometry;
	struct sc_ab0_backend backend;
	struct sc_ab0_control control;
};

static int sc_ab0_errno(const struct sc_ab0_tx_report *report)
{
	if (report->result == SC_AB0_TX_OK)
		return 0;
	if (report->result == SC_AB0_TX_AUTHORIZATION)
		return -EPERM;
	if (report->result == SC_AB0_TX_ARGUMENT)
		return -EINVAL;
	if (report->backend_error)
		return report->backend_error < 0 ? report->backend_error : -EIO;
	if (report->end_error)
		return report->end_error < 0 ? report->end_error : -EIO;
	return -EUCLEAN;
}

static int sc_ab0_read(void *priv, unsigned int offset, void *value, size_t bytes)
{
	struct sc_ab0_nvmem *state = priv;
	struct sc_ab0_tx_report report;

	mutex_lock(&state->lock);
	if (state->stopped) {
		mutex_unlock(&state->lock);
		return -ENODEV;
	}
	sc_lk_ab0_control_read(&state->control, offset, value, bytes, &report);
	mutex_unlock(&state->lock);
	return sc_ab0_errno(&report);
}

static int sc_ab0_write(void *priv, unsigned int offset, void *value, size_t bytes)
{
	struct sc_ab0_nvmem *state = priv;
	struct sc_ab0_tx_report report;
	int ret;

	/* capable() checks init_user_ns, including for callers in a child userns. */
	mutex_lock(&state->lock);
	if (state->stopped) {
		mutex_unlock(&state->lock);
		return -ENODEV;
	}
	sc_lk_ab0_control_write(&state->control, offset, value, bytes,
			      capable(CAP_SYS_BOOT) ? 1 : 0, &report);
	ret = sc_ab0_errno(&report);
	if (ret)
		dev_err_ratelimited(&state->provider,
			"boot acknowledgement failed: phase=%u bank=%u completed=%x error=%d cleanup=%d\n",
			report.result, report.failed_bank, report.completed_mask,
			report.backend_error, report.end_error);
	mutex_unlock(&state->lock);
	return ret;
}

static void sc_ab0_release(struct device *dev)
{
	struct sc_ab0_nvmem *state = container_of(dev, struct sc_ab0_nvmem, provider);

	kvfree(state->control.page);
	kvfree(state->control.scratch);
	kvfree(state->control.snapshot);
	kfree(state);
}

/* Optional logical selector. Keep the one-byte boot-success ABI and
 * the default (acknowledgement only) permission unchanged. */
static int sc_ab0_preference(struct device *dev, int request)
{
	struct sc_ab0_nvmem *state = container_of(dev, struct sc_ab0_nvmem, provider);
	struct sc_ab0_control *c = &state->control;
	struct sc_ab0_tx_report report = {};
	int selected = -1, ret;

	mutex_lock(&state->lock);
	if (state->stopped) {
		ret = -ENODEV;
	} else {
		ret = sc_lk_ab0_select(request, &selected, c->backend, c->context,
				       c->geometry, c->booted_slot, c->snapshot,
				       c->snapshot_bytes, c->scratch, c->scratch_bytes,
				       c->page, c->page_bytes, &report);
		ret = ret == SC_AB0_TX_OK ? selected : (sc_ab0_errno(&report) ?: -EIO);
	}
	mutex_unlock(&state->lock);
	return ret;
}

static ssize_t next_slot_show(struct device *dev, struct device_attribute *attr, char *buf)
{
	int slot = sc_ab0_preference(dev, -1);

	if (slot < 0)
		return slot;
	return sysfs_emit(buf, "%c\n", 'a' + slot);
}

static ssize_t next_slot_store(struct device *dev, struct device_attribute *attr,
			       const char *buf, size_t count)
{
	int ret;

	if (!capable(CAP_SYS_BOOT))
		return -EPERM;
	if (count != 2 || buf[1] != '\n' || (buf[0] != 'a' && buf[0] != 'b'))
		return -EINVAL;
	ret = sc_ab0_preference(dev, buf[0] - 'a');
	if (ret < 0)
		return ret;
	return count;
}
static DEVICE_ATTR_ADMIN_RW(next_slot);

static void sc_ab0_stop(void *priv)
{
	struct sc_ab0_nvmem *state = priv;

	/* Native nvmem_unregister() only drops a kref. Drain active requests and
	 * deny late consumers before the backing driver releases its resources.
	 * The NVMEM device's parent reference keeps this small provider alive until
	 * every retained consumer releases it; only its device release frees state.
	 */
	mutex_lock(&state->lock);
	if (state->stopped) {
		mutex_unlock(&state->lock);
		return;
	}
	state->stopped = true;
	state->control.context = NULL;
	mutex_unlock(&state->lock);
	nvmem_unregister(state->nvmem);
	device_unregister(&state->provider);
}

int sc_lk_ab0_nvmem_register(struct device *dev, const struct sc_ab0_geometry *geometry,
		const struct sc_ab0_backend *backend, void *ctx, struct device_node *node)
{
	struct sc_ab0_nvmem *state;
	struct nvmem_config config = {};
	size_t bytes;
	int ret, slot;

	/* Geometry validator bounds multiplication before any allocation. */
	if (!dev || !geometry || !backend || geometry->copies > SC_AB0_MAX_COPIES ||
	    geometry->erase_bytes > 1024U * 1024U)
		return -EINVAL;
	bytes = geometry->copies * geometry->erase_bytes;
	if (!sc_lk_ab0_geometry_valid(geometry, bytes))
		return -EINVAL;
	slot = sc_lk_ab0_booted_slot(saved_command_line);
	if (slot < 0 || !(geometry->allowed_slots & (1U << slot)))
		return -EPERM;
	state = kzalloc(sizeof(*state), GFP_KERNEL);
	if (!state)
		return -ENOMEM;
	device_initialize(&state->provider);
	state->provider.parent = dev;
	state->provider.release = sc_ab0_release;
	ret = dev_set_name(&state->provider, "boot-success");
	if (ret)
		goto put_provider;
	state->geometry = *geometry;
	state->backend = *backend;
	state->control = (struct sc_ab0_control) {
		.backend = &state->backend, .context = ctx, .geometry = &state->geometry,
		.booted_slot = slot, .snapshot_bytes = bytes,
		.scratch_bytes = geometry->erase_bytes, .page_bytes = geometry->page_bytes,
	};
	mutex_init(&state->lock);
	state->control.snapshot = kvzalloc(bytes, GFP_KERNEL);
	state->control.scratch = kvzalloc(geometry->erase_bytes, GFP_KERNEL);
	state->control.page = kvzalloc(geometry->page_bytes, GFP_KERNEL);
	if (!state->control.snapshot || !state->control.scratch || !state->control.page) {
		ret = -ENOMEM;
		goto put_provider;
	}
	if (!sc_lk_ab0_control_valid(&state->control)) {
		ret = -EINVAL;
		goto put_provider;
	}
	ret = device_add(&state->provider);
	if (ret)
		goto put_provider;
	config.dev = &state->provider;
	config.of_node = node;
	config.owner = THIS_MODULE;
	config.name = "boot-success";
	config.id = NVMEM_DEVID_AUTO;
	config.priv = state;
	config.size = 1;
	config.word_size = 1;
	config.stride = 1;
	config.root_only = true;
	config.read_only = false;
	/* This logical provider has no WP pin. Keep pin I/O outside the stopped
	 * callback from acquiring a backing-driver resource through its DT node.
	 */
	config.ignore_wp = true;
	config.reg_read = sc_ab0_read;
	config.reg_write = sc_ab0_write;
	state->nvmem = nvmem_register(&config);
	if (IS_ERR(state->nvmem)) {
		ret = PTR_ERR(state->nvmem);
		device_unregister(&state->provider);
		return ret;
	}
	/* Persistent selection is independent of boot acknowledgement. A board
	 * opting in must also have an independent route back from recovery. */
	if (of_property_read_bool(node, "mediatek,allow-slot-switch") &&
	    device_create_file(&state->provider, &dev_attr_next_slot))
		dev_warn(dev, "boot slot selection unavailable\n");
	return devm_add_action_or_reset(dev, sc_ab0_stop, state);
put_provider:
	put_device(&state->provider);
	return ret;
}
