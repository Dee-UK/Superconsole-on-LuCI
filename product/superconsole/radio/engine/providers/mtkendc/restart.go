package mtkendc

import (
	"modemctl/contract"
	"time"
)

func (x Exchange) restart() contract.Outcome { return x.cycle(time.Sleep) }

func (x Exchange) cycle(wait func(time.Duration)) contract.Outcome {
	// The caller checked normal functionality before changing the switch.
	// Even a lost off reply can mean the modem is in flight mode.
	x.response("AT+CFUN=4")
	wait(3 * time.Second)
	off := x.radio("4")
	for i := 0; i < 3; i++ {
		x.response("AT+CFUN=1")
		wait(2 * time.Second)
		if x.radio("1") {
			if !off {
				return contract.Outcome{Result: contract.ResultUnknown, Detail: "Radio is on but the restart could not be confirmed."}
			}
			return contract.Outcome{Result: contract.ResultVerified}
		}
	}
	return contract.Outcome{Result: contract.ResultUnknown, Detail: "Could not confirm the radio came back on. Check the radio immediately."}
}
