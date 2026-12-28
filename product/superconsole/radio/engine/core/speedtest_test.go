package core

import (
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"
)

func TestDownloadSampleCapAndHTTPError(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/error" {
			w.WriteHeader(503)
			return
		}
		w.Write([]byte(strings.Repeat("x", 2048)))
	}))
	defer server.Close()
	n, _, err := DownloadSample(server.Client(), server.URL, 1000, time.Second)
	if err != nil || n != 1000 {
		t.Fatalf("%d %v", n, err)
	}
	if _, _, err := DownloadSample(server.Client(), server.URL+"/error", 1000, time.Second); err == nil {
		t.Fatal("HTTP failure treated as speed result")
	}
}
func TestDownloadSampleStopsStalledBody(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Write([]byte("x"))
		w.(http.Flusher).Flush()
		<-r.Context().Done()
	}))
	defer server.Close()
	start := time.Now()
	n, _, err := DownloadSample(server.Client(), server.URL, 1000, 50*time.Millisecond)
	if err != nil || n != 1 || time.Since(start) > time.Second {
		t.Fatalf("%d %v", n, err)
	}
}
