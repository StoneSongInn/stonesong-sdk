package rulesets

import (
	"bytes"
	"embed"
	"encoding/json"
	"io/fs"
	"path"

	"github.com/StoneSongInn/stonesong-sdk/go/rulesets/srd52"
)

// data holds the bundled rulesets, copied from the repository's rulesets/
// directory by tools/bundle_rulesets.py.
//
//go:embed data
var data embed.FS

// installers holds the hook installers of bundled rulesets, by id. core has
// none.
var installers = map[string]Installer{"srd52": srd52.Install}

// bundledDocuments returns the bundled ruleset documents, in id order.
func bundledDocuments() ([]map[string]any, error) {
	entries, err := fs.ReadDir(data, "data") // sorted by name
	if err != nil {
		return nil, err
	}
	var documents []map[string]any
	for _, entry := range entries {
		if !entry.IsDir() {
			continue
		}
		raw, err := data.ReadFile(path.Join("data", entry.Name(), "ruleset.json"))
		if err != nil {
			return nil, err
		}
		decoder := json.NewDecoder(bytes.NewReader(raw))
		decoder.UseNumber()
		var document map[string]any
		if err := decoder.Decode(&document); err != nil {
			return nil, err
		}
		documents = append(documents, document)
	}
	return documents, nil
}

// DefaultRegistry returns a new registry holding the bundled rulesets and
// their hook installers. Each call returns an independent registry. It
// panics if the bundled data is invalid, which the module's tests rule out.
func DefaultRegistry() *Registry {
	documents, err := bundledDocuments()
	if err != nil {
		panic("rulesets: reading bundled rulesets: " + err.Error())
	}
	registry := NewRegistry()
	for _, document := range documents {
		id, _ := document["id"].(string)
		if _, err := registry.Register(document, installers[id]); err != nil {
			panic("rulesets: invalid bundled ruleset " + id + ": " + err.Error())
		}
	}
	return registry
}

// Load composes a ruleset from DefaultRegistry. A nil explicit configuration
// comes from EnvironmentVariable, then ./stonesong-sdk.json, then core (see
// LoadConfig).
func Load(explicit *Config) (*Ruleset, error) {
	config, err := LoadConfig(explicit)
	if err != nil {
		return nil, err
	}
	return DefaultRegistry().Load(config)
}
