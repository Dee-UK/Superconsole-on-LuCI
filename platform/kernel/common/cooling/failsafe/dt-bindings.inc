/* SPDX-License-Identifier: GPL-2.0-only */
/* Standard cooling-maps are the sole inventory: no board names or second list. */
static unsigned int sc_thermal_required_bindings(struct thermal_cooling_device *cdev)
{
	struct device_node *zones, *zone, *maps, *map;
	unsigned int required = 0;

	if (!cdev->np)
		return 1;
	zones = of_find_node_by_name(NULL, "thermal-zones");
	if (!zones)
		return 1;
	for_each_available_child_of_node(zones, zone) {
		maps = of_get_child_by_name(zone, "cooling-maps");
		for_each_child_of_node(maps, map) {
			int count, i;

			count = of_count_phandle_with_args(map, "cooling-device", "#cooling-cells");
			if (count <= 0)
				goto invalid;
			for (i = 0; i < count; i++) {
				struct of_phandle_args spec;
				bool match;

				if (of_parse_phandle_with_args(map, "cooling-device", "#cooling-cells", i, &spec))
					goto invalid;
				match = spec.np == cdev->np;
				of_node_put(spec.np);
				if (match) {
					if (spec.args_count < 2 || required == UINT_MAX - 1)
						goto invalid;
					required++;
				}
			}
		}
		of_node_put(maps);
	}
	of_node_put(zones);
	return required ? required : 1;
invalid:
	/* An unreadable inventory cannot establish complete sensor coverage. */
	of_node_put(map);
	of_node_put(maps);
	of_node_put(zone);
	of_node_put(zones);
	pr_warn("thermal cooling maps invalid; retaining maximum fault demand\n");
	return UINT_MAX;
}
