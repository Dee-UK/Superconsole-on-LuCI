package main

import (
	"bufio"
	"errors"
	"fmt"
	"os"
	"strings"

	"golang.org/x/term"
)

// input reads answers from the terminal, or line by line from a pipe.
type input struct {
	terminal bool
	lines    *bufio.Reader
}

func newInput() *input {
	return &input{terminal: term.IsTerminal(int(os.Stdin.Fd())), lines: bufio.NewReader(os.Stdin)}
}

func (in *input) line(prompt string) (string, error) {
	fmt.Print(prompt)
	text, err := in.lines.ReadString('\n')
	if !in.terminal {
		fmt.Println()
	}
	if err != nil && text == "" {
		return "", errors.New("no answer")
	}
	return strings.TrimSpace(text), nil
}

// secret does not show what is typed.
func (in *input) secret(prompt string) (string, error) {
	fmt.Print(prompt)
	defer fmt.Println()
	if in.terminal {
		b, err := term.ReadPassword(int(os.Stdin.Fd()))
		return string(b), err
	}
	text, err := in.lines.ReadString('\n')
	if err != nil && text == "" {
		return "", errors.New("no answer")
	}
	return strings.TrimRight(text, "\r\n"), nil
}
