package cherysdk

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"reflect"
	"strings"
	"testing"
)

type cheryTripVectors struct {
	VIN  string
	NTSP struct {
		Routes  map[string]string
		Request map[string]any
		Data    map[string]any
	}
}

func loadCheryTripVectors(t *testing.T) cheryTripVectors {
	t.Helper()
	source, e := os.ReadFile("testdata/trip_vectors.json")
	if e != nil {
		t.Fatal(e)
	}
	var v cheryTripVectors
	if e = json.Unmarshal(source, &v); e != nil {
		t.Fatal(e)
	}
	return v
}

type cheryTripFixture struct {
	rows       []any
	paths      []string
	bodies     []map[string]any
	lists      int
	payload    any
	stringBody bool
	mode       string
}

func newCheryTripFixture(t *testing.T, vin string, platform any) (*Client, *cheryTripFixture) {
	t.Helper()
	f := &cheryTripFixture{rows: []any{map[string]any{"vin": vin, "platform": platform, "tripSwitchStatus": "0"}}}
	var c *Client
	handler := func(r *http.Request) (*http.Response, error) {
		if strings.Contains(r.URL.Path, "car-manage/list") {
			f.lists++
			return response(200, zyTripJSON(map[string]any{"status": 200, "data": f.rows})), nil
		}
		f.paths = append(f.paths, r.URL.Path)
		if r.Method != "POST" {
			t.Fatal("trip read must use OEM POST")
		}
		wire, _ := io.ReadAll(r.Body)
		var body map[string]any
		if decode(wire, &body) != nil {
			t.Fatal("invalid trip JSON")
		}
		dtsp := strings.HasPrefix(r.URL.Path, "/cheryAppData/")
		if dtsp {
			var plain map[string]any
			if decode([]byte(text(body["data"])), &plain) != nil {
				t.Fatal("invalid DTSP envelope")
			}
			body = plain
			if r.Header.Get("userId") != "synthetic-trip-user" || r.Header.Get("Authorization") != "" || r.Header.Get("access_token") != "fixture-sdk" {
				t.Fatal("DTSP trip identity changed")
			}
		} else {
			if !strings.HasPrefix(r.URL.Path, "/asd/v1/vehicle/drive/record") || r.URL.String() != strings.TrimRight(c.cfg.NTSPBase, "/")+r.URL.Path {
				t.Fatal("wrong NTSP trip route")
			}
			if r.Header.Get("Authorization") != "fixture-sdk" || r.Header.Get("userId") != "fixture-user" || r.Header.Get("access_token") != "" {
				t.Fatal("NTSP trip identity mixed")
			}
			if len(body) != 1 || body["vin"] != vin {
				t.Fatal("NTSP trip body must contain only bound VIN")
			}
			signature, e := sign(body, c.cfg.NTSPSecret, r.Header.Get("nonce"), r.Header.Get("timestamp"), c.cfg.Brand)
			if e != nil || signature != r.Header.Get("sign") {
				t.Fatal("NTSP trip normal signing")
			}
		}
		f.bodies = append(f.bodies, body)
		switch f.mode {
		case "business":
			return response(200, `{"code":"A00088","message":"synthetic trip refusal"}`), nil
		case "http":
			return response(503, `{}`), nil
		case "json":
			return response(200, `{`), nil
		case "lost":
			return nil, fmt.Errorf("synthetic lost response")
		}
		payload := f.payload
		if f.stringBody {
			payload = zyTripJSON(payload)
		}
		if dtsp {
			return response(200, zyTripJSON(map[string]any{"resultCode": "200", "data": payload})), nil
		}
		return response(200, zyTripJSON(map[string]any{"code": "000000", "body": payload})), nil
	}
	c = explicitReadClient(t, handler)
	return c, f
}
func cheryTripReads(c *Client) map[string]func(context.Context, string) (any, error) {
	return map[string]func(context.Context, string) (any, error){"state": c.TripRecordState, "last": c.LastTrip, "detail": c.LastTripDetail, "week": c.TripRecords}
}

func TestCheryNTSPTripReadsSharedRoutesAndRawShapes(t *testing.T) {
	v := loadCheryTripVectors(t)
	ctx := context.Background()
	for _, platform := range []any{0, "0", json.Number("0.0"), json.Number("0e0")} {
		for _, encoded := range []bool{false, true} {
			c, f := newCheryTripFixture(t, v.VIN, platform)
			f.stringBody = encoded
			if _, present := c.session.SDK["dtspUserId"]; present {
				t.Fatal("NTSP fixture must not have DTSP identity")
			}
			for kind, read := range cheryTripReads(c) {
				f.payload = v.NTSP.Data[kind]
				got, e := read(ctx, v.VIN)
				if e != nil || zyTripJSON(got) != zyTripJSON(f.payload) {
					t.Fatal("NTSP raw trip shape changed", kind, e)
				}
				if f.paths[len(f.paths)-1] != v.NTSP.Routes[kind] || !reflect.DeepEqual(f.bodies[len(f.bodies)-1], v.NTSP.Request) {
					t.Fatal("NTSP trip request vector", kind)
				}
			}
			if f.lists != 4 || len(f.paths) != 4 {
				t.Fatal("trip query bypassed current account or repeated")
			}
		}
	}
	c, f := newCheryTripFixture(t, v.VIN, 0)
	for _, encoded := range []bool{false, true} {
		f.stringBody = encoded
		for _, payload := range []any{nil, []any{}, map[string]any{}, map[string]any{"points": nil, "unknown": "preserve"}} {
			f.payload = payload
			got, e := c.TripRecords(ctx, "")
			if e != nil || zyTripJSON(got) != zyTripJSON(payload) {
				t.Fatal("NTSP null/object/array raw return", e)
			}
		}
	}
}
func TestCheryTripsRejectUnknownPlatformsAndForeignBinding(t *testing.T) {
	v := loadCheryTripVectors(t)
	ctx := context.Background()
	for _, platform := range []any{2, "2", nil, true, false, "unknown", "0.0", json.Number("0.5"), []any{}, map[string]any{}} {
		c, f := newCheryTripFixture(t, v.VIN, platform)
		for _, read := range cheryTripReads(c) {
			if _, e := read(ctx, v.VIN); e == nil || len(f.paths) != 0 {
				t.Fatal("unsupported platform sent trip", platform)
			}
		}
	}
	for _, mode := range []string{"foreign", "duplicate"} {
		c, f := newCheryTripFixture(t, v.VIN, 0)
		if mode == "foreign" {
			f.rows = []any{map[string]any{"vin": "LVVTEST0000000002", "platform": 0}}
		} else {
			f.rows = append(f.rows, f.rows[0])
		}
		for _, read := range cheryTripReads(c) {
			if _, e := read(ctx, v.VIN); e == nil || len(f.paths) != 0 {
				t.Fatal("foreign/ambiguous VIN sent trip", mode)
			}
		}
	}
	c, f := newCheryTripFixture(t, v.VIN, 0)
	f.payload = v.NTSP.Data["week"]
	if _, e := c.TripRecords(ctx, v.VIN); e != nil {
		t.Fatal(e)
	}
	f.rows = []any{}
	if _, e := c.TripRecords(ctx, v.VIN); e == nil || len(f.paths) != 1 {
		t.Fatal("trip reused stale binding")
	}
}
func TestCheryNTSPTripFailuresNeverFallbackOrWrite(t *testing.T) {
	v := loadCheryTripVectors(t)
	ctx := context.Background()
	for _, mode := range []string{"business", "http", "json", "lost"} {
		c, f := newCheryTripFixture(t, v.VIN, 0)
		f.mode = mode
		for _, read := range cheryTripReads(c) {
			before := len(f.paths)
			_, e := read(ctx, v.VIN)
			if e == nil || len(f.paths) != before+1 {
				t.Fatal("NTSP trip error retried", mode)
			}
			if mode == "business" {
				var business *BusinessError
				if !errors.As(e, &business) || business.Code != "A00088" || business.ServerMessage != "synthetic trip refusal" {
					t.Fatal("NTSP business failure lost", e)
				}
			}
		}
	}
	c, f := newCheryTripFixture(t, v.VIN, 0)
	if _, e := c.OneDayTrips(ctx, v.VIN, "2026-12-12"); e == nil || len(f.paths) != 0 {
		t.Fatal("NTSP guessed DTSP day path")
	}
	if _, e := c.SwitchOperate(ctx, v.VIN, 1); e == nil || len(f.paths) != 0 {
		t.Fatal("NTSP trip helper changed record switch")
	}
}
func TestCheryDTSPTripReadsRemainUnchanged(t *testing.T) {
	v := loadCheryTripVectors(t)
	ctx := context.Background()
	for _, platform := range []any{1, "1", json.Number("1.0"), json.Number("1e0")} {
		c, f := newCheryTripFixture(t, v.VIN, platform)
		c.session.SDK["dtspUserId"] = "synthetic-trip-user"
		f.payload = map[string]any{"points": []any{}}
		for _, row := range []struct {
			read func(context.Context, string) (any, error)
			kind string
		}{{c.TripRecordState, "switchData"}, {c.LastTrip, "lastTime"}, {c.LastTripDetail, "lastTimeDetailed"}} {
			if got, e := row.read(ctx, v.VIN); e != nil || zyTripJSON(got) != zyTripJSON(f.payload) {
				t.Fatal("DTSP trip regression", e)
			}
			want := map[string]any{"vin": v.VIN}
			if row.kind == "switchData" {
				want["userId"] = "synthetic-trip-user"
			}
			last := len(f.paths) - 1
			if f.paths[last] != "/cheryAppData/vehicleTripRecord/"+row.kind || !reflect.DeepEqual(f.bodies[last], want) {
				t.Fatal("DTSP original route/body changed")
			}
		}
		before := len(f.paths)
		if _, e := c.TripRecords(ctx, v.VIN); e == nil || len(f.paths) != before {
			t.Fatal("DTSP week path guessed")
		}
	}
}
