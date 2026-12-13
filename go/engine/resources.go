package engine

import (
	"github.com/StoneSongInn/stonesong-sdk/go/rng"
	"github.com/StoneSongInn/stonesong-sdk/go/specerr"
)

// ResourceChange is the outcome of changing a resource.
type ResourceChange struct {
	// Before is the amount before the change.
	Before int64 `json:"before"`
	// After is the amount after the change.
	After int64 `json:"after"`
	// Requested is the change asked for.
	Requested int64 `json:"requested"`
	// Applied is After - Before, smaller in magnitude than Requested when
	// clamping occurs.
	Applied int64 `json:"applied"`
}

// Resource is a clamped quantity that is spent and restored, such as hit
// points. Create one with NewResource or ResourceFromMap.
type Resource struct {
	current, minimum, maximum int64
}

// NewResource creates a resource; current is clamped into [minimum,
// maximum]. All three must be safe integers with minimum <= maximum and
// maximum - minimum <= 2^53 - 1, or the result is specerr.InvalidDefinition.
func NewResource(minimum, maximum, current int64) (*Resource, error) {
	if !inSafeRange(minimum) || !inSafeRange(maximum) || !inSafeRange(current) {
		return nil, subjectError(specerr.InvalidDefinition, "")
	}
	if minimum > maximum || maximum-minimum > rng.MaxSafeInteger {
		return nil, subjectError(specerr.InvalidDefinition, "")
	}
	return &Resource{current: max(minimum, min(current, maximum)), minimum: minimum, maximum: maximum}, nil
}

// ResourceFromMap creates a resource from its serialized form, as decoded by
// encoding/json (preferably with Decoder.UseNumber). "maximum" is required;
// "current" defaults to the maximum and "minimum" to 0.
func ResourceFromMap(m map[string]any) (*Resource, error) {
	invalid := subjectError(specerr.InvalidDefinition, "")
	if !hasOnly(m, "current", "minimum", "maximum") {
		return nil, invalid
	}
	rawMaximum, ok := m["maximum"]
	if !ok {
		return nil, invalid
	}
	maximum, ok := safeInt(rawMaximum)
	if !ok {
		return nil, invalid
	}
	current := maximum
	if raw := m["current"]; raw != nil {
		if current, ok = safeInt(raw); !ok {
			return nil, invalid
		}
	}
	var minimum int64
	if raw, present := m["minimum"]; present {
		if minimum, ok = safeInt(raw); !ok {
			return nil, invalid
		}
	}
	return NewResource(minimum, maximum, current)
}

// Current returns the present amount.
func (r *Resource) Current() int64 { return r.current }

// Minimum returns the lowest allowed amount.
func (r *Resource) Minimum() int64 { return r.minimum }

// Maximum returns the highest allowed amount.
func (r *Resource) Maximum() int64 { return r.maximum }

// Change adds amount (negative to spend), clamped to the range. An amount
// that is not a safe integer is specerr.InvalidAmount; a failed change leaves
// the resource unchanged.
func (r *Resource) Change(amount int64) (ResourceChange, error) {
	if !inSafeRange(amount) {
		return ResourceChange{}, subjectError(specerr.InvalidAmount, "")
	}
	return r.apply(amount)
}

// Set sets the amount, clamped to the range. An amount that is not a safe
// integer is specerr.InvalidAmount, and a requested change (amount -
// current) outside the safe range is specerr.Overflow; a failed set leaves
// the resource unchanged.
func (r *Resource) Set(amount int64) (ResourceChange, error) {
	if !inSafeRange(amount) {
		return ResourceChange{}, subjectError(specerr.InvalidAmount, "")
	}
	return r.apply(amount - r.current)
}

func (r *Resource) apply(requested int64) (ResourceChange, error) {
	if !inSafeRange(requested) {
		return ResourceChange{}, subjectError(specerr.Overflow, "")
	}
	before := r.current
	after := max(r.minimum, min(before+requested, r.maximum))
	r.current = after
	return ResourceChange{Before: before, After: after, Requested: requested, Applied: after - before}, nil
}
