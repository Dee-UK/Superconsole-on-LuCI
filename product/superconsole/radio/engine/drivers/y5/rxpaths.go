package y5

import "modemctl/mtkphy"

type rxPathReport = mtkphy.RXPathReport
type rxPathDetail = mtkphy.RXPathDetail

var parseRXPathReport = mtkphy.ParseRXPathReport
var relabelRXPaths = mtkphy.RelabelRXPaths
