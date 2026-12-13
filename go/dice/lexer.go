package dice

import (
	"regexp"
	"strconv"
	"strings"

	"github.com/StoneSongInn/stonesong-sdk/go/rng"
	"github.com/StoneSongInn/stonesong-sdk/go/specerr"
)

const (
	maxLength    = 1000
	maxDiceCount = 1000
	maxDiceSides = 1000000
)

type tokenKind int

const (
	tokInteger tokenKind = iota
	tokDice
	tokIdentifier
	tokOperator
	tokLParen
	tokRParen
	tokComma
	tokEnd
)

type token struct {
	kind     tokenKind
	text     string
	position int
	number   int64     // tokInteger
	dice     *DiceNode // tokDice (position already set)
}

var (
	integerPattern    = regexp.MustCompile(`^[0-9]+$`)
	dicePattern       = regexp.MustCompile(`^(?i)([0-9]*)d([0-9]+|%)(?:(kh|kl|dh|dl|k)([0-9]*))?$`)
	identifierPattern = regexp.MustCompile(`^[a-z_][a-z0-9_]*(?:\.[a-z_][a-z0-9_]*)*$`)
	selectorModes     = map[string]SelectorMode{
		"k": KeepHighest, "kh": KeepHighest, "kl": KeepLowest, "dh": DropHighest, "dl": DropLowest,
	}
)

func isWordChar(c byte) bool {
	return c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c >= '0' && c <= '9' || c == '_' || c == '.' || c == '%'
}

// tokenize splits text, already checked to be ASCII, into tokens ending with
// tokEnd. See "Lexing words" in spec/expressions.md.
func tokenize(text string) ([]token, error) {
	var tokens []token
	for i := 0; i < len(text); {
		c := text[i]
		switch {
		case c == ' ' || c == '\t' || c == '\r' || c == '\n':
			i++
		case strings.IndexByte("+-*/", c) >= 0:
			tokens = append(tokens, token{kind: tokOperator, text: text[i : i+1], position: i})
			i++
		case c == '(':
			tokens = append(tokens, token{kind: tokLParen, text: "(", position: i})
			i++
		case c == ')':
			tokens = append(tokens, token{kind: tokRParen, text: ")", position: i})
			i++
		case c == ',':
			tokens = append(tokens, token{kind: tokComma, text: ",", position: i})
			i++
		case isWordChar(c):
			start := i
			for i < len(text) && isWordChar(text[i]) {
				i++
			}
			tok, err := classify(text[start:i], start)
			if err != nil {
				return nil, err
			}
			tokens = append(tokens, tok)
		default:
			return nil, specerr.New(specerr.UnexpectedCharacter, i)
		}
	}
	return append(tokens, token{kind: tokEnd, position: len(text)}), nil
}

// parseBounded parses a decimal string, reporting false if it exceeds limit.
func parseBounded(digits string, limit int64) (int64, bool) {
	value, err := strconv.ParseInt(digits, 10, 64)
	if err != nil || value > limit {
		return 0, false
	}
	return value, true
}

func classify(word string, position int) (token, error) {
	if integerPattern.MatchString(word) {
		value, ok := parseBounded(word, rng.MaxSafeInteger)
		if !ok {
			return token{}, specerr.New(specerr.NumberOutOfRange, position)
		}
		return token{kind: tokInteger, text: word, position: position, number: value}, nil
	}
	if m := dicePattern.FindStringSubmatch(word); m != nil {
		node, err := diceNode(m[1], m[2], m[3], m[4], position)
		if err != nil {
			return token{}, err
		}
		return token{kind: tokDice, text: word, position: position, dice: node}, nil
	}
	if identifierPattern.MatchString(word) {
		return token{kind: tokIdentifier, text: word, position: position}, nil
	}
	return token{}, specerr.New(specerr.InvalidToken, position)
}

func diceNode(countText, sidesText, modeText, selectorCountText string, position int) (*DiceNode, error) {
	count := int64(1)
	if countText != "" {
		value, ok := parseBounded(countText, maxDiceCount)
		if !ok || value < 1 {
			return nil, specerr.New(specerr.DiceCountOutOfRange, position)
		}
		count = value
	}
	sides := int64(100)
	if sidesText != "%" {
		value, ok := parseBounded(sidesText, maxDiceSides)
		if !ok || value < 1 {
			return nil, specerr.New(specerr.DiceSidesOutOfRange, position)
		}
		sides = value
	}
	var selector *Selector
	if modeText != "" {
		mode := selectorModes[strings.ToLower(modeText)]
		upper := count
		if mode == DropHighest || mode == DropLowest {
			upper = count - 1
		}
		n := int64(1)
		if selectorCountText != "" {
			value, ok := parseBounded(selectorCountText, upper)
			if !ok {
				return nil, specerr.New(specerr.SelectorCountOutOfRange, position)
			}
			n = value
		}
		if n < 1 || n > upper {
			return nil, specerr.New(specerr.SelectorCountOutOfRange, position)
		}
		selector = &Selector{Mode: mode, Count: int(n)}
	}
	return &DiceNode{Count: int(count), Sides: sides, Selector: selector, Pos: position}, nil
}
