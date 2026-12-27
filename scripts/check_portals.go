// Check the public HTTPS and content-negotiation contracts of Exergism Commons.
package main

import (
	"crypto/tls"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/url"
	"os"
	"regexp"
	"strings"
	"time"
)

var client = &http.Client{Timeout: 20 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}

func request(address, accept string) (*http.Response, error) {
	req, err := http.NewRequest(http.MethodGet, address, nil)
	if err != nil {
		return nil, err
	}
	if accept != "" {
		req.Header.Set("Accept", accept)
	}
	req.Header.Set("User-Agent", "Exergism-Commons-maintenance/1.0")
	return client.Do(req)
}

func checkRepresentation(address, accept, expectedType string) error {
	response, err := request(address, accept)
	if err != nil {
		return err
	}
	defer response.Body.Close()
	if response.StatusCode != http.StatusOK || !strings.HasPrefix(response.Header.Get("Content-Type"), expectedType) {
		return fmt.Errorf("%s: expected 200 %s, got %d %q", address, expectedType, response.StatusCode, response.Header.Get("Content-Type"))
	}
	fmt.Printf("OK %s (%s)\n", address, expectedType)
	return nil
}

func checkRedirect(host string) error {
	response, err := request("http://"+host+"/", "")
	if err != nil {
		return err
	}
	defer response.Body.Close()
	location, err := response.Location()
	if err != nil || response.StatusCode < 300 || response.StatusCode >= 400 || location.Scheme != "https" || location.Hostname() != host {
		return fmt.Errorf("%s: HTTP must redirect to HTTPS on the same host", host)
	}
	fmt.Printf("OK HTTP redirect %s\n", host)
	return nil
}

func checkTLS(group tls.CurveID) error {
	connection, err := tls.DialWithDialer(&net.Dialer{Timeout: 20 * time.Second}, "tcp", "id.exergism.org:443", &tls.Config{
		ServerName:       "id.exergism.org",
		MinVersion:       tls.VersionTLS13,
		MaxVersion:       tls.VersionTLS13,
		CurvePreferences: []tls.CurveID{group},
	})
	if err != nil {
		return fmt.Errorf("ID TLS %s: %w", group, err)
	}
	defer connection.Close()
	state := connection.ConnectionState()
	if !state.HandshakeComplete || state.Version != tls.VersionTLS13 || state.CurveID != group || len(state.VerifiedChains) == 0 {
		return fmt.Errorf("ID TLS: expected verified TLS 1.3 with %s, got %s", group, state.CurveID)
	}
	fmt.Printf("OK ID TLS 1.3 %s with certificate verification\n", group)
	return nil
}

func readPublic(address string) ([]byte, error) {
	parsed, err := url.Parse(address)
	if err != nil || parsed.Scheme != "https" {
		return nil, fmt.Errorf("invalid HTTPS release URL: %s", address)
	}
	response, err := request(address, "")
	if err != nil {
		return nil, err
	}
	defer response.Body.Close()
	if response.StatusCode != http.StatusOK {
		return nil, fmt.Errorf("%s: HTTP %d", address, response.StatusCode)
	}
	return io.ReadAll(io.LimitReader(response.Body, 4<<20))
}

const caddyLatestURL = "https://github.com/caddyserver/caddy/releases/latest"

func latestCaddyRelease() (string, error) {
	// GitHub documents this canonical latest-release URL. Resolve its redirect
	// without following it or relying on the unauthenticated REST API quota.
	response, err := request(caddyLatestURL, "")
	if err != nil {
		return "", err
	}
	defer response.Body.Close()
	return caddyReleaseTag(response)
}

func caddyReleaseTag(response *http.Response) (string, error) {
	switch response.StatusCode {
	case http.StatusMovedPermanently, http.StatusFound, http.StatusSeeOther, http.StatusTemporaryRedirect, http.StatusPermanentRedirect:
	default:
		return "", fmt.Errorf("%s: expected latest release redirect, got HTTP %d", caddyLatestURL, response.StatusCode)
	}
	location, err := response.Location()
	if err != nil {
		return "", fmt.Errorf("%s: missing or invalid release redirect: %w", caddyLatestURL, err)
	}
	const prefix = "/caddyserver/caddy/releases/tag/"
	if location.Scheme != "https" || location.Host != "github.com" || location.User != nil || !strings.HasPrefix(location.Path, prefix) {
		return "", fmt.Errorf("%s: unexpected release redirect %q", caddyLatestURL, location)
	}
	tag := strings.TrimPrefix(location.Path, prefix)
	if !regexp.MustCompile(`^v\d+\.\d+\.\d+$`).MatchString(tag) {
		return "", fmt.Errorf("%s: expected stable Caddy release tag, got %q", caddyLatestURL, tag)
	}
	return tag, nil
}

func checkReviewedVersions() error {
	goMod, err := readPublic("https://raw.githubusercontent.com/Exergism-Commons/id/main/go.mod")
	if err != nil {
		return err
	}
	goVersion := regexp.MustCompile(`(?m)^toolchain (go\d+\.\d+\.\d+)$`).FindStringSubmatch(string(goMod))
	if len(goVersion) != 2 {
		return fmt.Errorf("ID does not declare a reviewed Go toolchain")
	}
	goReleases, err := readPublic("https://go.dev/dl/?mode=json")
	if err != nil {
		return err
	}
	var releases []struct {
		Version string `json:"version"`
		Stable  bool   `json:"stable"`
	}
	if err := json.Unmarshal(goReleases, &releases); err != nil || len(releases) == 0 || !releases[0].Stable {
		return fmt.Errorf("could not resolve latest stable Go release")
	}
	if releases[0].Version != goVersion[1] {
		return fmt.Errorf("review Go update: ID declares %s; current stable is %s", goVersion[1], releases[0].Version)
	}
	fmt.Printf("OK reviewed Go toolchain %s\n", goVersion[1])

	notices, err := readPublic("https://raw.githubusercontent.com/Exergism-Commons/id/main/THIRD_PARTY_NOTICES.md")
	if err != nil {
		return err
	}
	caddyVersions := regexp.MustCompile(`\*\*Caddy (\d+\.\d+\.\d+)\*\*`).FindAllStringSubmatch(string(notices), -1)
	if len(caddyVersions) == 0 {
		return fmt.Errorf("ID does not document a reviewed Caddy version")
	}
	reviewedCaddy := "v" + caddyVersions[len(caddyVersions)-1][1]
	latestCaddy, err := latestCaddyRelease()
	if err != nil {
		return err
	}
	if latestCaddy != reviewedCaddy {
		return fmt.Errorf("review Caddy update: ID documents %s; current stable is %s", reviewedCaddy, latestCaddy)
	}
	fmt.Printf("OK reviewed Caddy release %s\n", reviewedCaddy)
	return nil
}

func main() {
	failed := false
	report := func(err error) {
		if err != nil {
			fmt.Fprintln(os.Stderr, err)
			failed = true
		}
	}
	for _, host := range []string{"www.exergism.org", "governance.exergism.org", "funding.exergism.org", "id.exergism.org"} {
		report(checkRedirect(host))
		report(checkRepresentation("https://"+host+"/", "text/html", "text/html"))
	}
	report(checkRepresentation("https://id.exergism.org/commons", "text/turtle", "text/turtle"))
	report(checkRepresentation("https://id.exergism.org/context/funding/0.2.0-pre1", "application/ld+json", "application/ld+json"))
	report(checkTLS(tls.X25519MLKEM768))
	report(checkTLS(tls.X25519))
	report(checkReviewedVersions())
	if failed {
		os.Exit(1)
	}
}
