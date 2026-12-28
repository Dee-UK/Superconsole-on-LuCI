// sc-radio-mc7510 is the heritage name of the ZTE MC7510 adapter; kept so existing
// deployments and scripts keep working. New installations use superconsole-radiod.
package main

import "modemctl/providers/zte"

func main() { zte.Main() }
