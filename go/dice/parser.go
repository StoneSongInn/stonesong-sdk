package dice

import "github.com/StoneSongInn/stonesong-sdk/go/specerr"

// parse parses text into an expression tree, applying the checks in the order
// spec/expressions.md requires.
func parse(text string) (Node, error) {
	for i := 0; i < len(text); i++ {
		if text[i] > 0x7F {
			// Every earlier byte is ASCII, so the byte offset is the
			// character offset.
			return nil, specerr.New(specerr.UnexpectedCharacter, i)
		}
	}
	if len(text) > maxLength {
		return nil, specerr.New(specerr.ExpressionTooLong, maxLength)
	}
	tokens, err := tokenize(text)
	if err != nil {
		return nil, err
	}
	if tokens[0].kind == tokEnd {
		return nil, specerr.New(specerr.EmptyExpression, 0)
	}
	p := &parser{tokens: tokens}
	node, err := p.sum()
	if err != nil {
		return nil, err
	}
	if p.peek().kind != tokEnd {
		return nil, p.unexpected()
	}
	return node, nil
}

type parser struct {
	tokens []token
	index  int
}

func (p *parser) peek() token { return p.tokens[p.index] }

func (p *parser) next() token {
	tok := p.tokens[p.index]
	p.index++
	return tok
}

func (p *parser) isOperator(symbols string) bool {
	tok := p.peek()
	if tok.kind != tokOperator {
		return false
	}
	for i := 0; i < len(symbols); i++ {
		if tok.text[0] == symbols[i] {
			return true
		}
	}
	return false
}

func (p *parser) unexpected() error {
	tok := p.peek()
	if tok.kind == tokEnd {
		return specerr.New(specerr.UnexpectedEnd, tok.position)
	}
	return specerr.New(specerr.UnexpectedToken, tok.position)
}

func (p *parser) expect(kind tokenKind) error {
	if p.peek().kind != kind {
		return p.unexpected()
	}
	p.next()
	return nil
}

func (p *parser) sum() (Node, error) {
	node, err := p.product()
	for err == nil && p.isOperator("+-") {
		op := p.next()
		var right Node
		if right, err = p.product(); err == nil {
			node = &BinaryNode{Operator: op.text[0], Left: node, Right: right, Pos: op.position}
		}
	}
	return node, err
}

func (p *parser) product() (Node, error) {
	node, err := p.unary()
	for err == nil && p.isOperator("*/") {
		op := p.next()
		var right Node
		if right, err = p.unary(); err == nil {
			node = &BinaryNode{Operator: op.text[0], Left: node, Right: right, Pos: op.position}
		}
	}
	return node, err
}

func (p *parser) unary() (Node, error) {
	if p.isOperator("+-") {
		op := p.next()
		operand, err := p.unary()
		if err != nil {
			return nil, err
		}
		return &UnaryNode{Operator: op.text[0], Operand: operand, Pos: op.position}, nil
	}
	return p.primary()
}

func (p *parser) primary() (Node, error) {
	tok := p.peek()
	switch tok.kind {
	case tokInteger:
		p.next()
		return &NumberNode{Value: tok.number, Pos: tok.position}, nil
	case tokDice:
		p.next()
		return tok.dice, nil
	case tokIdentifier:
		p.next()
		if p.peek().kind == tokLParen {
			return p.call(tok)
		}
		if _, reserved := functions[tok.text]; reserved {
			return nil, specerr.New(specerr.ReservedName, tok.position)
		}
		return &VariableNode{Name: tok.text, Pos: tok.position}, nil
	case tokLParen:
		p.next()
		node, err := p.sum()
		if err != nil {
			return nil, err
		}
		if err := p.expect(tokRParen); err != nil {
			return nil, err
		}
		return node, nil
	}
	return nil, p.unexpected()
}

func (p *parser) call(name token) (Node, error) {
	fn, ok := functions[name.text]
	if !ok {
		return nil, specerr.New(specerr.UnknownFunction, name.position)
	}
	p.next() // "("
	var arguments []Node
	for {
		argument, err := p.sum()
		if err != nil {
			return nil, err
		}
		arguments = append(arguments, argument)
		if p.peek().kind != tokComma {
			break
		}
		p.next()
	}
	if err := p.expect(tokRParen); err != nil {
		return nil, err
	}
	if len(arguments) < fn.minArgs || (fn.maxArgs >= 0 && len(arguments) > fn.maxArgs) {
		return nil, specerr.New(specerr.WrongArgumentCount, name.position)
	}
	return &CallNode{Name: name.text, Arguments: arguments, Pos: name.position}, nil
}
