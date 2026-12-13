// Package specerr defines the errors described by the tabletopsdk
// specification.
//
// Every failure the specification describes is returned as an *Error carrying
// a stable Code and, where the specification defines one, a zero-based
// character Position in the input expression. Use errors.As to inspect it.
package specerr

import (
	"fmt"
	"strings"
)

// Code is an error code from spec/rng.md or spec/expressions.md.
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
}

// New returns an *Error with the given code and position.
func New(code Code, position int) *Error {
	return &Error{Code: code, Position: position}
}

// Error implements the error interface.
func (e *Error) Error() string {
	message := strings.ReplaceAll(string(e.Code), "_", " ")
	if e.Position == NoPosition {
		return message
	}
	return fmt.Sprintf("%s at position %d", message, e.Position)
}
