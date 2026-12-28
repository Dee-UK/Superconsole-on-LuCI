//go:build !operatortool

// superconsole-radio is the heritage name of the T750 console; kept so existing
// deployments and scripts keep working. New installations use superconsole-radiod.
package main

import "modemctl/providers/t750"

func main() { t750.Main() }
