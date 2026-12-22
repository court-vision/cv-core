package catalog

import (
	"encoding/json"
	"reflect"
	"testing"
)

// Every message of the catalog, as an empty struct to read one into.
func messages() map[string]any {
	return map[string]any{
		"SchedulePickup": &SchedulePickup{},
		"CancelPickup":   &CancelPickup{},
		"PickupRefusal":  &PickupRefusal{},
		"PickupAnswer":   &PickupAnswer{},
		"NightState":     &NightState{},
	}
}

type entry struct {
	Example map[string]any `json:"example"`
	Fields  map[string]struct {
		Optional bool `json:"optional"`
	} `json:"fields"`
}

func read(t *testing.T) map[string]entry {
	t.Helper()
	var all struct {
		Messages map[string]entry `json:"messages"`
	}
	if err := json.Unmarshal(JSON, &all); err != nil {
		t.Fatal(err)
	}
	if len(all.Messages) == 0 {
		t.Fatal("catalog.json has no messages")
	}
	return all.Messages
}

// The Python models read the same examples (tests/test_catalog.py), so the two
// sides agree on every field's name and form.
func TestEveryExampleComesThroughItsStructUnchanged(t *testing.T) {
	structs := messages()
	for name, m := range read(t) {
		into := structs[name]
		if into == nil {
			t.Errorf("%s has no struct in this test: add it to messages()", name)
			continue
		}
		raw, _ := json.Marshal(m.Example)
		if err := json.Unmarshal(raw, into); err != nil {
			t.Errorf("%s: %v", name, err)
			continue
		}
		back, _ := json.Marshal(into)
		var got map[string]any
		_ = json.Unmarshal(back, &got)
		if !reflect.DeepEqual(got, m.Example) {
			t.Errorf("%s went in as %s and came out as %s", name, raw, back)
		}
	}
}

func TestAnOptionalFieldLeftOutStaysOut(t *testing.T) {
	for name, m := range read(t) {
		raw, _ := json.Marshal(messages()[name]) // nothing set
		var got map[string]any
		_ = json.Unmarshal(raw, &got)
		for field, f := range m.Fields {
			if _, sent := got[field]; sent == f.Optional {
				t.Errorf("%s.%s: sent %v while optional is %v", name, field, sent, f.Optional)
			}
		}
	}
}
