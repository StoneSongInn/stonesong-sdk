package dice

import (
	"fmt"
	"strconv"
	"strings"

	"github.com/StoneSongInn/stonesong-sdk/go/rng"
	"github.com/StoneSongInn/stonesong-sdk/go/specerr"
)

// Node is a node of a parsed expression. Each node renders and evaluates
// itself. The interface is sealed: only this package defines nodes.
type Node interface {
	// Position is the node's zero-based offset in the expression.
	Position() int
	// Canonical returns the node's canonical text form.
	Canonical() string
	// Children returns the node's operands, in evaluation order.
	Children() []Node
	// collectVariables adds the names of variables the node refers to.
	collectVariables(names map[string]struct{})
	evaluate(ctx *evaluationContext) (int64, error)
}

type evaluationContext struct {
	source    rng.RandomSource
	variables map[string]int64
	dice      []DiceRoll
}

func checked(value int64, position int) (int64, error) {
	if value < -rng.MaxSafeInteger || value > rng.MaxSafeInteger {
		return 0, specerr.New(specerr.Overflow, position)
	}
	return value, nil
}

// NumberNode is an integer literal.
type NumberNode struct {
	Value int64
	Pos   int
}

func (n *NumberNode) Position() int                              { return n.Pos }
func (n *NumberNode) Canonical() string                          { return strconv.FormatInt(n.Value, 10) }
func (n *NumberNode) Children() []Node                           { return nil }
func (n *NumberNode) collectVariables(map[string]struct{})       {}
func (n *NumberNode) evaluate(*evaluationContext) (int64, error) { return n.Value, nil }

// VariableNode is a reference to a caller-supplied variable.
type VariableNode struct {
	Name string
	Pos  int
}

func (n *VariableNode) Position() int     { return n.Pos }
func (n *VariableNode) Canonical() string { return n.Name }
func (n *VariableNode) Children() []Node  { return nil }
func (n *VariableNode) collectVariables(names map[string]struct{}) {
	names[n.Name] = struct{}{}
}
func (n *VariableNode) evaluate(ctx *evaluationContext) (int64, error) {
	value, ok := ctx.variables[n.Name]
	if !ok {
		return 0, specerr.New(specerr.UnknownVariable, n.Pos)
	}
	return value, nil
}

// DiceNode is a dice term such as 4d6kh3.
type DiceNode struct {
	Count    int
	Sides    int64
	Selector *Selector
	Pos      int
}

func (n *DiceNode) Position() int    { return n.Pos }
func (n *DiceNode) Children() []Node { return nil }
func (n *DiceNode) Canonical() string {
	text := fmt.Sprintf("%dd%d", n.Count, n.Sides)
	if n.Selector != nil {
		text += fmt.Sprintf("%s%d", n.Selector.Mode.Short(), n.Selector.Count)
	}
	return text
}
func (n *DiceNode) collectVariables(map[string]struct{}) {}
func (n *DiceNode) evaluate(ctx *evaluationContext) (int64, error) {
	values := make([]int64, n.Count)
	for i := range values {
		value, err := ctx.source.IntBetween(1, n.Sides)
		if err != nil {
			return 0, err
		}
		values[i] = value
	}
	kept := make([]bool, n.Count)
	if n.Selector != nil {
		kept = n.Selector.Kept(values)
	} else {
		for i := range kept {
			kept[i] = true
		}
	}
	var subtotal int64
	rolls := make([]DieRoll, n.Count)
	for i, value := range values {
		rolls[i] = DieRoll{Value: value, Kept: kept[i]}
		if kept[i] {
			subtotal += value
		}
	}
	var selector *Selector
	if n.Selector != nil {
		copied := *n.Selector
		selector = &copied
	}
	ctx.dice = append(ctx.dice, DiceRoll{
		Notation: n.Canonical(),
		Position: n.Pos,
		Count:    n.Count,
		Sides:    n.Sides,
		Selector: selector,
		Rolls:    rolls,
		Subtotal: subtotal,
	})
	return checked(subtotal, n.Pos)
}

// UnaryNode is a sign applied to an operand: -x or +x.
type UnaryNode struct {
	Operator byte
	Operand  Node
	Pos      int
}

func (n *UnaryNode) Position() int     { return n.Pos }
func (n *UnaryNode) Canonical() string { return "(" + string(n.Operator) + n.Operand.Canonical() + ")" }
func (n *UnaryNode) Children() []Node  { return []Node{n.Operand} }
func (n *UnaryNode) collectVariables(names map[string]struct{}) {
	n.Operand.collectVariables(names)
}
func (n *UnaryNode) evaluate(ctx *evaluationContext) (int64, error) {
	value, err := n.Operand.evaluate(ctx)
	if err != nil {
		return 0, err
	}
	if n.Operator == '-' {
		value = -value
	}
	return checked(value, n.Pos)
}

// BinaryNode is an arithmetic operation: +, -, *, or /.
type BinaryNode struct {
	Operator    byte
	Left, Right Node
	Pos         int
}

func (n *BinaryNode) Position() int    { return n.Pos }
func (n *BinaryNode) Children() []Node { return []Node{n.Left, n.Right} }
func (n *BinaryNode) Canonical() string {
	return "(" + n.Left.Canonical() + " " + string(n.Operator) + " " + n.Right.Canonical() + ")"
}
func (n *BinaryNode) collectVariables(names map[string]struct{}) {
	n.Left.collectVariables(names)
	n.Right.collectVariables(names)
}
func (n *BinaryNode) evaluate(ctx *evaluationContext) (int64, error) {
	a, err := n.Left.evaluate(ctx)
	if err != nil {
		return 0, err
	}
	b, err := n.Right.evaluate(ctx)
	if err != nil {
		return 0, err
	}
	// Operands are within ±(2^53 - 1), so + and - cannot overflow int64.
	switch n.Operator {
	case '+':
		return checked(a+b, n.Pos)
	case '-':
		return checked(a-b, n.Pos)
	case '*':
		if a != 0 && abs(b) > rng.MaxSafeInteger/abs(a) {
			return 0, specerr.New(specerr.Overflow, n.Pos)
		}
		return checked(a*b, n.Pos)
	default:
		if b == 0 {
			return 0, specerr.New(specerr.DivisionByZero, n.Pos)
		}
		return checked(floorDiv(a, b), n.Pos)
	}
}

func abs(x int64) int64 {
	if x < 0 {
		return -x
	}
	return x
}

// floorDiv divides rounding toward negative infinity. Go's / truncates.
func floorDiv(a, b int64) int64 {
	q := a / b
	if a%b != 0 && (a < 0) != (b < 0) {
		q--
	}
	return q
}

type function struct {
	minArgs, maxArgs int // maxArgs < 0 means unlimited
	apply            func(args []int64) int64
}

// functions are the built-in functions of spec/expressions.md.
var functions = map[string]function{
	"min": {1, -1, func(args []int64) int64 {
		result := args[0]
		for _, v := range args[1:] {
			result = min(result, v)
		}
		return result
	}},
	"max": {1, -1, func(args []int64) int64 {
		result := args[0]
		for _, v := range args[1:] {
			result = max(result, v)
		}
		return result
	}},
	"abs":   {1, 1, func(args []int64) int64 { return abs(args[0]) }},
	"clamp": {3, 3, func(args []int64) int64 { return max(args[1], min(args[0], args[2])) }},
}

// CallNode is a call to a built-in function.
type CallNode struct {
	Name      string
	Arguments []Node
	Pos       int
}

func (n *CallNode) Position() int { return n.Pos }
func (n *CallNode) Children() []Node {
	return append([]Node(nil), n.Arguments...)
}
func (n *CallNode) Canonical() string {
	parts := make([]string, len(n.Arguments))
	for i, argument := range n.Arguments {
		parts[i] = argument.Canonical()
	}
	return n.Name + "(" + strings.Join(parts, ", ") + ")"
}
func (n *CallNode) collectVariables(names map[string]struct{}) {
	for _, argument := range n.Arguments {
		argument.collectVariables(names)
	}
}
func (n *CallNode) evaluate(ctx *evaluationContext) (int64, error) {
	values := make([]int64, len(n.Arguments))
	for i, argument := range n.Arguments {
		value, err := argument.evaluate(ctx)
		if err != nil {
			return 0, err
		}
		values[i] = value
	}
	return checked(functions[n.Name].apply(values), n.Pos)
}
