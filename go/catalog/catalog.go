// Package catalog is the Go side of cv-core's catalog: every message that
// crosses a service on its way through Restate, typed once in
// cv_core/catalog/catalog.yaml. catalog_gen.go is generated from it.
//
// A struct reads a message from an older or newer end: a field it doesn't know
// is dropped, and one that was left out holds its zero value (nil where the
// catalog says optional). So a message that passes through a Go service comes
// out with only the fields this version of the catalog has.
package catalog

import _ "embed"

// JSON is the whole catalog as data: the messages with their fields, an example
// and a JSON Schema each, the objects with their handlers and steps, and the
// clocks. For tests, and for anything that draws it.
//
//go:embed catalog.json
var JSON []byte
