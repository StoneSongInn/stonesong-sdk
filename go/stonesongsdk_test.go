package stonesongsdk

import (
	"os"
	"strings"
	"testing"
)

func TestVersionMatchesRepository(t *testing.T) {
	data, err := os.ReadFile("../VERSION")
	if err != nil {
		t.Fatalf("reading VERSION: %v", err)
	}
	if want := strings.TrimSpace(string(data)); Version != want {
		t.Errorf("Version = %q, want %q", Version, want)
	}
}
