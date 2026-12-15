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
	"regexp"
	"strings"
	"testing"
	"time"
)

type zyTripVectors struct {
	VIN    string
	Zhiyun struct {
		GlobalID       string         `json:"global_id"`
		DefaultRequest map[string]any `json:"default_request"`
		CursorRequest  map[string]any `json:"cursor_request"`
		Vehicle        map[string]any
		Data           map[string]any
		EmptyData      map[string]any `json:"valid_empty_data"`
		OptionalLists  map[string]any `json:"valid_optional_lists"`
		MalformedData  []any          `json:"malformed_data"`
	}
}

func loadZYTripVectors(t *testing.T) zyTripVectors {
	t.Helper()
	data, e := os.ReadFile("testdata/trip_vectors.json")
	if e != nil {
		t.Fatal(e)
	}
	var vectors zyTripVectors
	if e = json.Unmarshal(data, &vectors); e != nil {
		t.Fatal(e)
	}
	return vectors
}

type zyTripReply struct {
	status int
	body   string
	err    error
}
type zyTripHTTP struct {
	t       *testing.T
	replies []zyTripReply
	calls   []map[string]any
}

func (h *zyTripHTTP) Do(r *http.Request) (*http.Response, error) {
	h.t.Helper()
	if r.Method != "POST" || r.URL.String() != ZhiyunEndpoint {
		h.t.Fatal("trip endpoint/method changed")
	}
	for key, value := range map[string]string{"Content-Type": "application/json", "Accept": "application/json", "User-Agent": "Android Device"} {
		if r.Header.Get(key) != value {
			h.t.Fatal("trip header", key)
		}
	}
	if deadline, ok := r.Context().Deadline(); !ok || time.Until(deadline) > 65*time.Second {
		h.t.Fatal("trip timeout missing")
	}
	var request map[string]any
	if json.NewDecoder(r.Body).Decode(&request) != nil {
		h.t.Fatal("trip request JSON")
	}
	if len(request) != 6 || request["version"] != "0300" || request["businessId"] != "100" || request["globalId"] != "synthetic-global-trip" {
		h.t.Fatal("trip session envelope")
	}
	id, ok := request["requestId"].(string)
	if !ok || !regexp.MustCompile(`^[0-9a-f]{32}$`).MatchString(id) {
		h.t.Fatal("trip request nonce")
	}
	for _, call := range h.calls {
		if call["requestId"] == id {
			h.t.Fatal("request nonce reused")
		}
	}
	service := request["serviceType"]
	if service != "900" && service != "973" {
		h.t.Fatal("trip invoked unrelated/read-write service")
	}
	h.calls = append(h.calls, request)
	if len(h.replies) == 0 {
		h.t.Fatal("trip retry or unexpected request")
	}
	reply := h.replies[0]
	h.replies = h.replies[1:]
	if reply.err != nil {
		return nil, reply.err
	}
	return &http.Response{StatusCode: reply.status, Body: io.NopCloser(strings.NewReader(reply.body))}, nil
}
func zyTripJSON(value any) string { data, _ := json.Marshal(value); return string(data) }
func zyTripOK(data any) zyTripReply {
	return zyTripReply{status: 200, body: zyTripJSON(map[string]any{"resultCode": "0200", "data": data})}
}
func zyTripCars(rows ...any) zyTripReply {
	if rows == nil {
		rows = []any{}
	}
	return zyTripOK(map[string]any{"vehicleList": rows})
}
func newZYTripClient(t *testing.T, replies ...zyTripReply) (*ZhiyunClient, *zyTripHTTP) {
	t.Helper()
	h := &zyTripHTTP{t: t, replies: replies}
	c, e := NewZhiyunClient(ZhiyunSession{DeviceID: "synthetic-trip-device", GlobalID: "synthetic-global-trip"}, h)
	if e != nil {
		t.Fatal(e)
	}
	if len(h.calls) != 0 {
		t.Fatal("constructor performed HTTP")
	}
	return c, h
}

func TestZhiyunTripRecordsSharedTreeAndRequests(t *testing.T) {
	v := loadZYTripVectors(t)
	for _, request := range []map[string]any{v.Zhiyun.DefaultRequest, v.Zhiyun.CursorRequest} {
		c, h := newZYTripClient(t, zyTripCars(v.Zhiyun.Vehicle), zyTripOK(v.Zhiyun.Data))
		got, e := c.TripRecords(context.Background(), v.VIN, request["searchDateId"].(string))
		if e != nil || !reflect.DeepEqual(got, v.Zhiyun.Data) {
			t.Fatal("raw trip tree changed", e)
		}
		if len(h.calls) != 2 || h.calls[0]["serviceType"] != "900" || h.calls[1]["serviceType"] != "973" || !reflect.DeepEqual(h.calls[0]["data"], map[string]any{}) || !reflect.DeepEqual(h.calls[1]["data"], request) {
			t.Fatal("900 then exact 973 body")
		}
		if c.ExportSession().GlobalID != v.Zhiyun.GlobalID {
			t.Fatal("trip read changed session")
		}
	}
	for _, flag := range []any{"0", "1", nil, false} {
		vehicle := map[string]any{"vin": v.VIN, "dateList": []any{}, "is_tracks_open": flag, "tripSwitchStatus": "0"}
		c, h := newZYTripClient(t, zyTripCars(vehicle), zyTripOK(v.Zhiyun.EmptyData))
		if got, e := c.TripRecords(context.Background(), v.VIN, ""); e != nil || !reflect.DeepEqual(got, v.Zhiyun.EmptyData) || len(h.calls) != 2 {
			t.Fatal("list flags incorrectly gated trip read", e)
		}
	}
}
func TestZhiyunTripRecordsPreflightAndAccountBinding(t *testing.T) {
	v := loadZYTripVectors(t)
	c, h := newZYTripClient(t)
	for _, vin := range []string{"", strings.ToLower(v.VIN), " " + v.VIN, v.VIN + " ", "LVVTEST000000000I", "LVVTEST000000000O", "LVVTEST000000000Q", strings.Repeat("车", 17)} {
		if _, e := c.TripRecords(context.Background(), vin, ""); e == nil || len(h.calls) != 0 {
			t.Fatal("invalid VIN sent HTTP")
		}
	}
	for _, cursor := range []string{"has space", "\n", "\x7f", "游标", strings.Repeat("a", 129)} {
		if _, e := c.TripRecords(context.Background(), v.VIN, cursor); e == nil || len(h.calls) != 0 {
			t.Fatal("invalid cursor sent HTTP")
		}
	}
	for _, rows := range [][]any{{}, {map[string]any{"vin": "LVVTEST0000000002"}}, {v.Zhiyun.Vehicle, v.Zhiyun.Vehicle}} {
		c, h := newZYTripClient(t, zyTripCars(rows...))
		if _, e := c.TripRecords(context.Background(), v.VIN, ""); e == nil || len(h.calls) != 1 || h.calls[0]["serviceType"] != "900" {
			t.Fatal("unbound/duplicate VIN sent 973")
		}
	}
	c, h = newZYTripClient(t)
	c.session.GlobalID = ""
	if _, e := c.TripRecords(context.Background(), v.VIN, ""); e == nil || len(h.calls) != 0 {
		t.Fatal("trip read without current session")
	}
	c, h = newZYTripClient(t, zyTripCars(v.Zhiyun.Vehicle), zyTripOK(v.Zhiyun.EmptyData))
	if _, e := c.TripRecords(context.Background(), v.VIN, strings.Repeat("!", 128)); e != nil || len(h.calls) != 2 {
		t.Fatal("bounded opaque cursor", e)
	}
}
func TestZhiyunTripRecordsStrictSchemaAndOptionalLists(t *testing.T) {
	v := loadZYTripVectors(t)
	for _, data := range []map[string]any{v.Zhiyun.EmptyData, v.Zhiyun.OptionalLists, {"dateList": []any{map[string]any{}}, "unknown": nil}, {"dateList": []any{map[string]any{"list": []any{map[string]any{"points": nil}, map[string]any{"points": "opaque-points", "mileage": "3.2", "distance": "10分钟"}}}}}} {
		c, h := newZYTripClient(t, zyTripCars(v.Zhiyun.Vehicle), zyTripOK(data))
		if got, e := c.TripRecords(context.Background(), v.VIN, ""); e != nil || !reflect.DeepEqual(got, data) || len(h.calls) != 2 {
			t.Fatal("valid optional/raw trip tree changed", e)
		}
	}
	malformed := append(v.Zhiyun.MalformedData, "invalid", map[string]any{"dateList": []any{[]any{}}}, map[string]any{"dateList": []any{map[string]any{"list": []any{[]any{}}}}}, map[string]any{"dateList": []any{map[string]any{"list": "invalid"}}})
	for i, data := range malformed {
		c, h := newZYTripClient(t, zyTripCars(v.Zhiyun.Vehicle), zyTripOK(data))
		_, e := c.TripRecords(context.Background(), v.VIN, "")
		var z *ZhiyunError
		if !errors.As(e, &z) || z.Kind != "protocol" || len(h.calls) != 2 {
			t.Fatal("malformed trip tree accepted/retried", i, e)
		}
	}
}
func TestZhiyunTripRecordsErrorsAndInvalidation(t *testing.T) {
	v := loadZYTripVectors(t)
	for _, stage := range []string{"900", "973"} {
		for _, code := range []string{"0204", "0406", "0838"} {
			refusal := zyTripReply{status: 200, body: zyTripJSON(map[string]any{"resultCode": code, "resultMsg": "synthetic trip refusal", "data": v.Zhiyun.EmptyData})}
			replies := []zyTripReply{refusal}
			if stage == "973" {
				replies = []zyTripReply{zyTripCars(v.Zhiyun.Vehicle), refusal}
			}
			c, h := newZYTripClient(t, replies...)
			_, e := c.TripRecords(context.Background(), v.VIN, "")
			var z *ZhiyunError
			if !errors.As(e, &z) || z.Kind != "service" || z.Code != code || z.ServerMessage != "synthetic trip refusal" || strings.Contains(e.Error(), "refusal") || len(h.calls) != len(replies) {
				t.Fatal("trip business error lost/retried", stage, code, e)
			}
			if code == "0406" {
				if c.ExportSession().GlobalID != "" {
					t.Fatal("0406 did not clear session")
				}
				before := len(h.calls)
				if _, e = c.TripRecords(context.Background(), v.VIN, ""); e == nil || len(h.calls) != before {
					t.Fatal("0406 attempted login/retry")
				}
			}
		}
	}
	for _, stage := range []string{"900", "973"} {
		for _, bad := range []zyTripReply{{status: 503, body: "{}"}, {status: 200, body: "{"}, {status: 200, body: "[]"}, {status: 200, body: "null"}, {err: fmt.Errorf("synthetic transport loss")}} {
			replies := []zyTripReply{bad}
			if stage == "973" {
				replies = []zyTripReply{zyTripCars(v.Zhiyun.Vehicle), bad}
			}
			c, h := newZYTripClient(t, replies...)
			if _, e := c.TripRecords(context.Background(), v.VIN, ""); e == nil || len(h.calls) != len(replies) {
				t.Fatal("trip transport/http/json failure retried", stage)
			}
		}
	}
}
