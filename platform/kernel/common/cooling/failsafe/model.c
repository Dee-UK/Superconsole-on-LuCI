/* SPDX-License-Identifier: GPL-2.0-only */
/* Execute the actual native validity helper on ordinary objects/lock oracles. */
#include <stdbool.h>
#include <stddef.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "floor.h"
#ifndef CONFIG_SC_THERMAL_CDEV_FAILSAFE
#define CONFIG_SC_THERMAL_CDEV_FAILSAFE 1
#endif
#ifndef MODEL_ERROR
#define MODEL_ERROR (-37)
#endif
#define IS_ENABLED(x) (x)
#define CHECK(x) do { if (!(x)) { fprintf(stderr, "FAIL line %d: %s\n", __LINE__, #x); exit(1); } } while (0)
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x, value) ((x) = (value))
struct mutex { int held; };
static void mutex_lock(struct mutex *m) { CHECK(!m->held); m->held = 1; }
static void mutex_unlock(struct mutex *m) { CHECK(m->held); m->held = 0; }
#define lockdep_assert_held(m) CHECK((m)->held)
struct list_head { struct list_head *next, *prev; };
static void list_init(struct list_head *h) { h->next = h->prev = h; }
static void list_add(struct list_head *n, struct list_head *h)
{ n->prev = h->prev; n->next = h; h->prev->next = n; h->prev = n; }
static bool list_empty(const struct list_head *h) { return h->next == h; }
#define list_for_each_entry(pos, head, member) \
	for (struct list_head *node = (head)->next; node != (head) && \
		((pos) = (__typeof__(pos))((char *)node - offsetof(__typeof__(*(pos)), member)), true); node = node->next)
struct thermal_cooling_device;
struct thermal_zone_device;
struct thermal_instance {
	struct thermal_cooling_device *cdev;
	struct thermal_zone_device *tz;
	struct list_head cdev_node, trip_node;
	unsigned long target;
};
struct thermal_trip_desc { struct list_head thermal_instances; };
struct thermal_zone_device {
	struct mutex lock;
	bool sc_sensor_fault;
	struct thermal_trip_desc trips[1];
};
struct cooling_ops { bool sc_temperature_fail_safe; };
struct thermal_cooling_device {
	struct mutex lock;
	struct cooling_ops *ops;
	struct list_head thermal_instances;
	unsigned long max_state, current;
	bool updated, fail;
	unsigned int calls;
};
#define for_each_trip_desc(tz, td) for ((td) = (tz)->trips; (td) < (tz)->trips + 1; (td)++)
static int __thermal_cdev_update(struct thermal_cooling_device *cdev)
{
	struct thermal_instance *instance;
	unsigned long target = 0;
	bool fault = false;
	lockdep_assert_held(&cdev->lock);
	list_for_each_entry(instance, &cdev->thermal_instances, cdev_node) {
		fault |= instance->tz->sc_sensor_fault;
		if (instance->target != ULONG_MAX && instance->target > target) target = instance->target;
	}
	target = sc_thermal_fault_floor(target, cdev->max_state,
		IS_ENABLED(CONFIG_SC_THERMAL_CDEV_FAILSAFE) && cdev->ops->sc_temperature_fail_safe,
		!list_empty(&cdev->thermal_instances), fault);
	cdev->calls++;
	if (cdev->fail) return MODEL_ERROR;
	cdev->current = target;
	return 0;
}
#include "sensor-validity.inc"
static unsigned int cases;
static struct cooling_ops opted = {true}, ordinary = {false};
static struct thermal_zone_device zones[3];
static struct thermal_cooling_device fans[3];
static struct thermal_instance bindings[5];
static void initialize(void)
{
	const unsigned int owners[] = {0, 0, 1, 2, 2}, devices[] = {0, 1, 0, 0, 2};
	const unsigned long targets[] = {1, 2, 3, 2, 2};
	memset(zones, 0, sizeof(zones)); memset(fans, 0, sizeof(fans)); memset(bindings, 0, sizeof(bindings));
	for (unsigned int i = 0; i < 3; i++) {
		zones[i].sc_sensor_fault = true; list_init(&zones[i].trips[0].thermal_instances);
		fans[i].ops = i == 2 ? &ordinary : &opted; fans[i].max_state = 4; fans[i].current = i == 2 ? 2 : 4;
		list_init(&fans[i].thermal_instances);
	}
	for (unsigned int i = 0; i < 5; i++) {
		struct thermal_instance *b = &bindings[i]; b->tz = &zones[owners[i]]; b->cdev = &fans[devices[i]]; b->target = targets[i];
		list_add(&b->trip_node, &b->tz->trips[0].thermal_instances); list_add(&b->cdev_node, &b->cdev->thermal_instances);
	}
}
static void update(unsigned int zone, bool valid)
{
	mutex_lock(&zones[zone].lock); sc_thermal_sensor_validity(&zones[zone], valid); mutex_unlock(&zones[zone].lock);
	for (unsigned int i = 0; i < 3; i++) CHECK(!fans[i].lock.held && !zones[i].lock.held);
}
int main(void)
{
	for (unsigned long maximum = 0; maximum <= 16; maximum++)
		for (unsigned long requested = 0; requested <= maximum; requested++)
			for (unsigned int enabled = 0; enabled < 2; enabled++)
				for (unsigned int binding = 0; binding < 2; binding++)
					for (unsigned int fault = 0; fault < 2; fault++) {
						unsigned long result = sc_thermal_fault_floor(requested, maximum, enabled, binding, fault);
						CHECK(result >= requested && result <= maximum);
						if (!enabled || (binding && !fault)) CHECK(result == requested);
						else CHECK(result == maximum);
						cases++;
					}
	const unsigned int permutations[6][3] = {{0,1,2},{0,2,1},{1,0,2},{1,2,0},{2,0,1},{2,1,0}};
	for (unsigned int mask = 0; mask < 8; mask++)
		for (unsigned int p = 0; p < 6; p++) {
			initialize(); unsigned int expected = 7;
			for (unsigned int n = 0; n < 3; n++) {
				unsigned int z = permutations[p][n]; bool valid = !(mask & (1U << z)); update(z, valid);
				if (IS_ENABLED(CONFIG_SC_THERMAL_CDEV_FAILSAFE)) {
					expected = (expected & ~(1U << z)) | (mask & (1U << z));
					for (unsigned int i = 0; i < 3; i++) CHECK(zones[i].sc_sensor_fault == !!(expected & (1U << i)));
					CHECK(fans[0].current == (expected ? 4 : 3));
					CHECK(fans[1].current == ((expected & 1) ? 4 : 2));
				} else {
					CHECK(fans[0].current == 4 && fans[1].current == 4);
					CHECK(!fans[0].calls && !fans[1].calls);
				}
				CHECK(fans[2].current == 2 && !fans[2].calls);
				CHECK(bindings[0].target == 1 && bindings[1].target == 2 && bindings[2].target == 3);
				cases++;
			}
		}
	initialize(); fans[0].fail = true; fans[0].current = 1; update(0, false);
	if (IS_ENABLED(CONFIG_SC_THERMAL_CDEV_FAILSAFE)) {
		CHECK(!fans[0].updated && fans[0].current == 1 && fans[0].calls == 1);
		fans[0].fail = false; update(0, false);
		CHECK(fans[0].updated && fans[0].current == 4 && fans[0].calls == 2);
		update(0, true); unsigned int calls = fans[0].calls; update(0, true);
		CHECK(fans[0].calls == calls); /* Valid unchanged samples need no forced update. */
	}
	cases++;
	printf("PASS %u native cooling fault-floor cases; ordinary memory/lock oracle only\n", cases);
	return 0;
}
