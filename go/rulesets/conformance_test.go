package rulesets

import (
	"reflect"
	"testing"

	"github.com/StoneSongInn/stonesong-sdk/go/internal/conformance"
)

func TestComposeVectors(t *testing.T) {
	var cases []struct {
		Name      string                 `json:"name"`
		Documents []map[string]any       `json:"documents"`
		Base      string                 `json:"base"`
		Overlays  []string               `json:"overlays"`
		Result    any                    `json:"result"`
		Error     *conformance.ErrorCase `json:"error"`
	}
	conformance.LoadNumbers(t, "rulesets/compose.json", &cases)
	for _, tc := range cases {
		t.Run(tc.Name, func(t *testing.T) {
			conformance.RunCase(t, tc.Result, tc.Error, func() (any, error) {
				registry := NewRegistry()
				for _, document := range tc.Documents {
					if _, err := registry.Register(document, nil); err != nil {
						return nil, err
					}
				}
				ruleset, err := registry.Compose(tc.Base, tc.Overlays...)
				if err != nil {
					return nil, err
				}
				return map[string]any{
					"components": ruleset.Components(),
					"template":   ruleset.Template().ToMap(),
					"units":      ruleset.Units(),
				}, nil
			})
		})
	}
}

func TestConfigVectors(t *testing.T) {
	var cases []struct {
		Name        string                 `json:"name"`
		Explicit    map[string]any         `json:"explicit"`
		Environment *string                `json:"environment"`
		File        *string                `json:"file"`
		Result      any                    `json:"result"`
		Error       *conformance.ErrorCase `json:"error"`
	}
	conformance.LoadNumbers(t, "rulesets/config.json", &cases)
	for _, tc := range cases {
		t.Run(tc.Name, func(t *testing.T) {
			conformance.RunCase(t, tc.Result, tc.Error, func() (any, error) {
				var explicit *Config
				if tc.Explicit != nil {
					config, err := ConfigFromMap(tc.Explicit)
					if err != nil {
						return nil, err
					}
					explicit = &config
				}
				environment := ""
				if tc.Environment != nil {
					environment = *tc.Environment
				}
				return ResolveConfig(explicit, environment, tc.File)
			})
		})
	}
}

func TestBundledVectors(t *testing.T) {
	var cases []struct {
		Name     string         `json:"name"`
		Base     string         `json:"base"`
		Overlays []string       `json:"overlays"`
		Unit     map[string]any `json:"unit"`
		Result   any            `json:"result"`
	}
	conformance.LoadNumbers(t, "rulesets/bundled.json", &cases)
	for _, tc := range cases {
		t.Run(tc.Name, func(t *testing.T) {
			ruleset, err := DefaultRegistry().Compose(tc.Base, tc.Overlays...)
			if err != nil {
				t.Fatal(err)
			}
			unit, err := ruleset.CreateUnit(tc.Unit)
			if err != nil {
				t.Fatal(err)
			}
			resolution, err := unit.Resolve()
			if err != nil {
				t.Fatal(err)
			}
			got := map[string]any{
				"components": ruleset.Components(),
				"template":   ruleset.Template().ToMap(),
				"resolution": resolution,
			}
			if g, w := conformance.Normalize(t, got), conformance.Normalize(t, tc.Result); !reflect.DeepEqual(g, w) {
				t.Errorf("result =\n%v\nwant\n%v", g, w)
			}
		})
	}
}
