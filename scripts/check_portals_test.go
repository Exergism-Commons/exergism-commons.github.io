package main

import (
	"net/http"
	"testing"
)

func TestCaddyReleaseTag(t *testing.T) {
	tests := []struct {
		name     string
		status   int
		location string
		want     string
	}{
		{"stable release", http.StatusFound, "https://github.com/caddyserver/caddy/releases/tag/v2.11.9", "v2.11.9"},
		{"new stable release", http.StatusTemporaryRedirect, "/caddyserver/caddy/releases/tag/v2.12.0", "v2.12.0"},
		{"unexpected success", http.StatusOK, "/caddyserver/caddy/releases/tag/v2.11.9", ""},
		{"forbidden", http.StatusForbidden, "", ""},
		{"rate limited", http.StatusTooManyRequests, "", ""},
		{"missing location", http.StatusFound, "", ""},
		{"malformed location", http.StatusFound, "https://%", ""},
		{"wrong host", http.StatusFound, "https://example.com/caddyserver/caddy/releases/tag/v2.11.9", ""},
		{"insecure scheme", http.StatusFound, "http://github.com/caddyserver/caddy/releases/tag/v2.11.9", ""},
		{"wrong repository", http.StatusFound, "/another/caddy/releases/tag/v2.11.9", ""},
		{"prerelease", http.StatusFound, "/caddyserver/caddy/releases/tag/v2.12.0-rc.1", ""},
		{"non-release redirect", http.StatusFound, "/login", ""},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			req, err := http.NewRequest(http.MethodGet, caddyLatestURL, nil)
			if err != nil {
				t.Fatal(err)
			}
			response := &http.Response{StatusCode: tt.status, Header: make(http.Header), Request: req}
			if tt.location != "" {
				response.Header.Set("Location", tt.location)
			}
			got, err := caddyReleaseTag(response)
			if tt.want == "" {
				if err == nil {
					t.Fatalf("expected error, got %q", got)
				}
				return
			}
			if err != nil || got != tt.want {
				t.Fatalf("got (%q, %v), want (%q, nil)", got, err, tt.want)
			}
		})
	}
}
