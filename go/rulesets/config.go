package rulesets

import (
	"bytes"
	"encoding/json"
	"errors"
	"io"
	"os"
	"path/filepath"

	"github.com/StoneSongInn/stonesong-sdk/go/specerr"
)

// EnvironmentVariable names the environment variable that selects a ruleset
// id, with no overlays.
const EnvironmentVariable = "STONESONG_SDK_RULESET"

// ConfigFile is the name of the configuration file read from the current
// directory.
const ConfigFile = "stonesong-sdk.json"

// configError is specerr.InvalidDefinition with subject "config".
func configError() *specerr.Error {
	return &specerr.Error{Code: specerr.InvalidDefinition, Position: specerr.NoPosition, Subject: "config"}
}

// Config selects a composition: a base ruleset and overlays. Create one with
// NewConfig or ConfigFromMap, which validate it.
type Config struct {
	// Ruleset is the base ruleset's id.
	Ruleset string `json:"ruleset"`
	// Overlays are the overlay ids, in order.
	Overlays []string `json:"overlays"`
}

// NewConfig creates a configuration. An invalid ruleset or overlay id is
// specerr.InvalidDefinition (subject: "config").
func NewConfig(ruleset string, overlays ...string) (Config, error) {
	if !IsRulesetID(ruleset) {
		return Config{}, configError()
	}
	for _, overlay := range overlays {
		if !IsRulesetID(overlay) {
			return Config{}, configError()
		}
	}
	return Config{Ruleset: ruleset, Overlays: append([]string{}, overlays...)}, nil
}

// ConfigFromMap creates a configuration from its serialized form, as decoded
// by encoding/json. Unknown fields, a missing ruleset, ill-typed fields, and
// invalid ids are specerr.InvalidDefinition (subject: "config").
func ConfigFromMap(m map[string]any) (Config, error) {
	if m == nil {
		return Config{}, configError()
	}
	for key := range m {
		if key != "ruleset" && key != "overlays" {
			return Config{}, configError()
		}
	}
	ruleset, ok := m["ruleset"].(string)
	if !ok {
		return Config{}, configError()
	}
	var overlays []string
	switch list := m["overlays"].(type) {
	case nil:
		if _, present := m["overlays"]; present {
			return Config{}, configError()
		}
	case []string:
		overlays = list
	case []any:
		for _, item := range list {
			id, ok := item.(string)
			if !ok {
				return Config{}, configError()
			}
			overlays = append(overlays, id)
		}
	default:
		return Config{}, configError()
	}
	return NewConfig(ruleset, overlays...)
}

// ToMap returns the configuration's serialized form, {"ruleset",
// "overlays"}.
func (c Config) ToMap() map[string]any {
	return map[string]any{"ruleset": c.Ruleset, "overlays": append([]string{}, c.Overlays...)}
}

// ResolveConfig returns the effective configuration from the first source
// present, as spec/rulesets.md defines: explicit (if not nil), then
// environment (the value of EnvironmentVariable; "" means unset), then file
// (the text of ConfigFile, if not nil), then {"ruleset": "core"}. Sources
// after the first one present are not read. An invalid configuration or
// malformed file is specerr.InvalidDefinition (subject: "config").
func ResolveConfig(explicit *Config, environment string, file *string) (Config, error) {
	if explicit != nil {
		return NewConfig(explicit.Ruleset, explicit.Overlays...)
	}
	if environment != "" {
		return NewConfig(environment)
	}
	if file != nil {
		decoder := json.NewDecoder(bytes.NewReader([]byte(*file)))
		decoder.UseNumber()
		var data any
		if err := decoder.Decode(&data); err != nil {
			return Config{}, configError()
		}
		if _, err := decoder.Token(); !errors.Is(err, io.EOF) {
			return Config{}, configError()
		}
		m, ok := data.(map[string]any)
		if !ok {
			return Config{}, configError()
		}
		return ConfigFromMap(m)
	}
	return NewConfig("core")
}

// LoadConfig resolves the configuration, reading EnvironmentVariable and
// ConfigFile in the current directory only when needed.
func LoadConfig(explicit *Config) (Config, error) {
	return LoadConfigFrom(explicit, os.Getenv, ".")
}

// LoadConfigFrom is LoadConfig with the environment read through getenv and
// ConfigFile read from dir ("" means the current directory). It fails with
// the error of reading the file, if any.
func LoadConfigFrom(explicit *Config, getenv func(string) string, dir string) (Config, error) {
	if explicit != nil {
		return ResolveConfig(explicit, "", nil)
	}
	if environment := getenv(EnvironmentVariable); environment != "" {
		return ResolveConfig(nil, environment, nil)
	}
	path := filepath.Join(dir, ConfigFile)
	info, err := os.Stat(path)
	if err != nil || !info.Mode().IsRegular() {
		return ResolveConfig(nil, "", nil)
	}
	data, err := os.ReadFile(path)
	if err != nil {
		return Config{}, err
	}
	text := string(data)
	return ResolveConfig(nil, "", &text)
}
