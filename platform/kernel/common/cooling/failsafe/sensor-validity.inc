/* SPDX-License-Identifier: GPL-2.0-only */
/* Included in the native thermal core, internal source interface v1. */
static void sc_thermal_sensor_validity(struct thermal_zone_device *tz, bool valid)
{
	struct thermal_trip_desc *td;
	struct thermal_instance *instance;
	if (!IS_ENABLED(CONFIG_SC_THERMAL_CDEV_FAILSAFE))
		return;
	lockdep_assert_held(&tz->lock);
	/* Keep invalid updates active: a failed actuator operation must be retried
	 * on the next sensor update, even when validity itself has not changed. */
	if (valid && !READ_ONCE(tz->sc_sensor_fault))
		return;
	WRITE_ONCE(tz->sc_sensor_fault, !valid);
	for_each_trip_desc(tz, td) {
		list_for_each_entry(instance, &td->thermal_instances, trip_node) {
			struct thermal_cooling_device *cdev = instance->cdev;

			if (!cdev->ops->sc_temperature_fail_safe)
				continue;
			mutex_lock(&cdev->lock);
			cdev->updated = !__thermal_cdev_update(cdev);
			mutex_unlock(&cdev->lock);
		}
	}
}
