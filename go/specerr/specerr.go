// Package specerr defines the errors described by the stonesong-sdk
// specification.
//
// Every failure the specification describes is returned as an *Error carrying
// a stable Code and, where the specification defines one, a zero-based
// character Position in the input expression and a Subject (the stat, check,
// or modifier involved, for engine errors). Use errors.As to inspect it.
package specerr

import (
	"errors"
	"fmt"
	"strings"
)

// Code is an error code from spec/rng.md, spec/expressions.md,
// spec/engine.md, spec/units.md, or spec/rulesets.md.
type Code string

// Error codes. The string values are part of the cross-language contract.
const (
	// Random number generation.
	InvalidSeed  Code = "invalid_seed"
	InvalidRange Code = "invalid_range"

	// Expression parsing.
	UnexpectedCharacter     Code = "unexpected_character"
	ExpressionTooLong       Code = "expression_too_long"
	EmptyExpression         Code = "empty_expression"
	InvalidToken            Code = "invalid_token"
	NumberOutOfRange        Code = "number_out_of_range"
	DiceCountOutOfRange     Code = "dice_count_out_of_range"
	DiceSidesOutOfRange     Code = "dice_sides_out_of_range"
	SelectorCountOutOfRange Code = "selector_count_out_of_range"
	UnknownFunction         Code = "unknown_function"
	WrongArgumentCount      Code = "wrong_argument_count"
	ReservedName            Code = "reserved_name"
	UnexpectedToken         Code = "unexpected_token"
	UnexpectedEnd           Code = "unexpected_end"

	// Expression evaluation.
	UnknownVariable Code = "unknown_variable"
	InvalidVariable Code = "invalid_variable"
	DivisionByZero  Code = "division_by_zero"
	Overflow        Code = "overflow"

	// Engine.
	InvalidDefinition  Code = "invalid_definition"
	InvalidModifier    Code = "invalid_modifier"
	InvalidAmount      Code = "invalid_amount"
	DiceNotAllowed     Code = "dice_not_allowed"
	CircularDependency Code = "circular_dependency"

	// Units.
	UnknownResource  Code = "unknown_resource"
	UnknownCheck     Code = "unknown_check"
	UnknownAction    Code = "unknown_action"
	UnknownCondition Code = "unknown_condition"

	// Rulesets.
	UnknownRuleset Code = "unknown_ruleset"
	UnknownUnit    Code = "unknown_unit"
)

// NoPosition is the Position of an error that has no location.
const NoPosition = -1

// Error is an error defined by the specification.
type Error struct {
	// Code identifies the error.
	Code Code
	// Position is the zero-based character offset in the expression, or
	// NoPosition.
	Position int
	// Subject is the name of the stat, check, or resource, the id of the
	// modifier, unit, or ruleset, or "config", involved in an error, or ""
	// for none.
	Subject string
}

// New returns an *Error with the given code and position.
func New(code Code, position int) *Error {
	return &Error{Code: code, Position: position}
}

// Error implements the error interface.
func (e *Error) Error() string {
	message := strings.ReplaceAll(string(e.Code), "_", " ")
	if e.Subject != "" {
		message += " in " + e.Subject
	}
	if e.Position == NoPosition {
		return message
	}
	return fmt.Sprintf("%s at position %d", message, e.Position)
}

// WithSubject returns err with its Subject set to subject if err is an *Error
// without a subject. The original error is not modified; a copy is returned.
// Any other error, or an *Error that already has a subject, is returned
// unchanged.
func WithSubject(err error, subject string) error {
	var specErr *Error
	if subject == "" || !errors.As(err, &specErr) || specErr.Subject != "" {
		return err
	}
	copied := *specErr
	copied.Subject = subject
	return &copied
}
