package cherysdk

import (
	"context"
	"errors"
	"io"
	"net/http"
	"os"
	"reflect"
	"strings"
	"testing"
)

func TestDTSPEnvelope(t *testing.T) {
	v, e := dtspEnvelope(map[string]any{"vin": testVIN}, "0123456789abcdef0123456789abcdef", "test-app", "test-secret")
	if e != nil || v["sign"] != "1JYOJA6XPLMN8JN7NZKYJHSYPJRYMF1DFZE7GQG+1BQ=" || v["data"] != `{"vin":"LAAAAAAAAAAAAAAAA"}` {
		t.Fatal("DTSP envelope golden")
	}
}
func TestDTSPMappings(t *testing.T) {
	for _, mode := range []struct{ a, b string }{{"0", "0"}, {"1", "3"}, {"2", "1"}} {
		_, b, e := dtspControl("window", map[string]any{"controlType": mode.a})
		if e != nil || b["windowState"] != mode.b {
			t.Fatal("window mapping")
		}
	}
	_, b, e := dtspControl("air", map[string]any{"airType": "1", "airControlType": "1", "times": "15", "frontDefrosting": "1"})
	if e != nil || b["airType"] != 1 || b["airTime"] != "15" || b["fWinHeatingState"] != "1" {
		t.Fatal("air wire types")
	}
	for _, tc := range []struct {
		action string
		p      map[string]any
	}{{"window", map[string]any{"lfType": 1}}, {"air", map[string]any{"uvDisinfection": "1"}}, {"find_car", map[string]any{"controlType": 1}}, {"warm_power", map[string]any{"controlType": "1"}}} {
		if _, _, e := dtspControl(tc.action, tc.p); e == nil {
			t.Fatal("unsupported DTSP action/field accepted")
		}
	}
}
func TestDTSPAirWire(t *testing.T) {
	raw, err := os.ReadFile("testdata/control_vectors.json")
	if err != nil {
		t.Fatal(err)
	}
	var fixture struct {
		Cases []struct{ Vehicle, Params, Expected map[string]any } `json:"dtsp_air_cases"`
	}
	if err = decode(raw, &fixture); err != nil || len(fixture.Cases) == 0 {
		t.Fatal("DTSP air vectors", err)
	}
	for i, row := range fixture.Cases {
		calls := 0
		c, err := NewClient(Options{HTTP: fakeHTTP(func(r *http.Request) (*http.Response, error) {
			calls++
			if strings.HasSuffix(r.URL.Path, "/car-manage/list") {
				row.Vehicle["vin"], row.Vehicle["platform"] = testVIN, 1
				car, err := compact(row.Vehicle)
				if err != nil {
					t.Fatal(err)
				}
				return response(200, `{"status":200,"data":[`+string(car)+`]}`), nil
			}
			if !strings.HasSuffix(r.URL.Path, "/vehicleCommand/airState") {
				t.Fatal(r.URL.Path)
			}
			raw, err := io.ReadAll(r.Body)
			if err != nil {
				t.Fatal(err)
			}
			var env struct{ Data string }
			if err = decode(raw, &env); err != nil {
				t.Fatal(err)
			}
			var body map[string]any
			if err = decode([]byte(env.Data), &body); err != nil {
				t.Fatal(err)
			}
			row.Expected["userId"], row.Expected["vin"] = "dtsp-test", testVIN
			if !reflect.DeepEqual(body, row.Expected) {
				t.Errorf("case %d: got %#v want %#v", i, body, row.Expected)
			}
			return response(200, `{"resultCode":"200","data":{"seq":"air-seq"}}`), nil
		})})
		if err != nil {
			t.Fatal(err)
		}
		if err = c.ImportSession(Session{Version: 1, App: map[string]any{"accessToken": "app"}, SDK: map[string]any{"sdk_token": "sdk-token", "userId": "test-user", "dtspUserId": "dtsp-test"}}); err != nil {
			t.Fatal(err)
		}
		ticket, err := c.Controls().Air(context.Background(), testVIN, row.Params, true)
		if err != nil || ticket.Seq != "air-seq" || calls != 2 {
			t.Fatal("DTSP climate submit", i, calls, err)
		}
	}
}

func TestDTSPStateControlAndReceipt(t *testing.T) {
	calls := 0
	fail := false
	c, e := NewClient(Options{HTTP: fakeHTTP(func(r *http.Request) (*http.Response, error) {
		if strings.Contains(r.URL.Path, "car-manage/list") {
			return response(200, `{"status":200,"data":[{"vin":"`+testVIN+`","platform":1,"autMethod":"1,2","vehicleTypeId":"test"}]}`), nil
		}
		calls++
		if r.URL.Host != "cloudrivechery.mychery.com:443" || r.Header.Get("userId") != "dtsp-user" || r.Header.Get("access_token") != "sdk-token" || r.Header.Get("nonce") == "" || r.Header.Get("timestamp") == "" || r.Header.Get("x-Rc-Pwd") != "" || r.Header.Get("Authorization") != "" {
			t.Fatal("DTSP host/header scope")
		}
		raw, _ := io.ReadAll(r.Body)
		var env map[string]any
		if e := decode(raw, &env); e != nil {
			t.Fatal(e)
		}
		var body map[string]any
		if e := decode([]byte(text(env["data"])), &body); e != nil {
			t.Fatal(e)
		}
		switch r.URL.Path {
		case "/cheryAppData/vehicleRealtimeData/getVehicleConditionData":
			return response(200, `{"resultCode":"200","data":"{\"vin\":\"`+testVIN+`\",\"doorLock\":\"0\"}"}`), nil
		case "/cheryAppData/baseData/vehicle/permissionList":
			if _, ok := body["appRoleTypeList"]; !ok {
				t.Fatal("permission key")
			}
			return response(200, `{"resultCode":"200","data":{}}`), nil
		case "/cheryAppControl/vehicleRemoteControl/vehicleCommand/doorState":
			if len(body) != 3 || body["doorState"] != "0" || body["userId"] != "dtsp-user" {
				t.Fatal("control common body")
			}
			if fail {
				return nil, errors.New("lost")
			}
			return response(200, `{"resultCode":"200","data":{"seq":"server-seq"}}`), nil
		case "/cheryAppControl/remoteResult/find":
			if len(body) != 2 || body["seq"] != "server-seq" {
				t.Fatal("receipt body")
			}
			return response(200, `{"resultCode":"200","data":{"vin":"`+testVIN+`","seq":"server-seq","result":0,"num":1}}`), nil
		case "/cheryAppData/vehicleTripRecord/switchData":
			if len(body) != 2 || body["userId"] != "dtsp-user" {
				t.Fatal("trip state scope")
			}
			return response(200, `{"resultCode":"200","data":{"switchState":1}}`), nil
		case "/cheryAppData/vehicleTripRecord/lastTime", "/cheryAppData/vehicleTripRecord/lastTimeDetailed":
			if len(body) != 1 || body["vin"] != testVIN {
				t.Fatal("trip read scope")
			}
			return response(200, `{"resultCode":"200","data":{"points":[]}}`), nil
		}
		t.Fatal("wrong route", r.URL.Path)
		return nil, nil
	})})
	if e != nil {
		t.Fatal(e)
	}
	if e = c.ImportSession(Session{Version: 1, App: map[string]any{"accessToken": "app"}, SDK: map[string]any{"sdk_token": "sdk-token", "userId": "ntsp-user", "dtspUserId": "dtsp-user"}}); e != nil {
		t.Fatal(e)
	}
	_ = c.SetControlCredential("opaque")
	if _, e = c.TripRecordState(context.Background(), testVIN); e != nil {
		t.Fatal(e)
	}
	if _, e = c.LastTrip(context.Background(), testVIN); e != nil {
		t.Fatal(e)
	}
	if _, e = c.LastTripDetail(context.Background(), testVIN); e != nil {
		t.Fatal(e)
	}
	if _, e = c.State(context.Background(), ""); e != nil {
		t.Fatal(e)
	}
	if _, e = c.Permissions(context.Background(), ""); e != nil {
		t.Fatal(e)
	}
	ticket, e := c.Lock(context.Background(), "")
	if e != nil || ticket.Seq != "server-seq" || ticket.Platform != 1 || !ticket.Accepted {
		t.Fatal("server ticket", e)
	}
	result, e := c.CommandResult(context.Background(), ticket)
	if e != nil || !result.Succeeded() {
		t.Fatal("DTSP receipt")
	}
	n := calls
	if _, e = c.QueryNTSP(context.Background(), "/asd/v1/rt/data", nil, ""); e == nil || calls != n {
		t.Fatal("NTSP leakage")
	}
	fail = true
	_, e = c.Lock(context.Background(), "")
	var uncertain *CommandUncertainError
	if !errors.As(e, &uncertain) || uncertain.Ticket.Seq != "" || uncertain.Ticket.Platform != 1 || calls != n+1 {
		t.Fatal("uncertain without retry")
	}
	if _, e = c.CommandResult(context.Background(), uncertain.Ticket); e == nil || calls != n+1 {
		t.Fatal("polled unavailable seq")
	}
}
func TestDTSPReceiptMatching(t *testing.T) {
	ticket := Ticket{VIN: testVIN, Seq: "s", Platform: 1}
	b := map[string]any{"vin": testVIN, "seq": "s", "result": 0, "num": 1}
	if !parseDTSPResult(b, ticket).Succeeded() {
		t.Fatal("final")
	}
	b["asyncLater"] = 1
	if parseDTSPResult(b, ticket).Status != "intermediate" {
		t.Fatal("async")
	}
	delete(b, "asyncLater")
	b["num"] = 0
	if parseDTSPResult(b, ticket).Status != "intermediate" {
		t.Fatal("num0")
	}
	b["vin"] = "other"
	if parseDTSPResult(b, ticket).Status != "pending" {
		t.Fatal("VIN mismatch")
	}
	b["vin"] = testVIN
	b["seq"] = "other"
	if parseDTSPResult(b, ticket).Status != "pending" {
		t.Fatal("seq mismatch")
	}
}

func TestDTSPServiceMessage(t *testing.T) {
	ticket := Ticket{VIN: testVIN, Seq: "message-seq", Platform: 1}
	for _, tc := range []struct {
		value any
		want  string
	}{{"车内有钥匙，无法远控", "车内有钥匙，无法远控"}, {nil, ""}, {12, ""}} {
		b := map[string]any{"vin": testVIN, "seq": ticket.Seq, "result": 1, "codeMsg": tc.value, "codeList": []any{map[string]any{"code": "12"}}}
		r := parseDTSPResult(b, ticket)
		if r.Message != tc.want || r.Status != "failed" || len(r.Reasons) != 1 {
			t.Fatal("message or original reason lost")
		}
		b["vin"] = "other"
		if parseDTSPResult(b, ticket).Message != "" {
			t.Fatal("mismatched receipt message leaked")
		}
	}
	if parseDTSPResult(map[string]any{"vin": testVIN, "seq": ticket.Seq, "result": 0}, ticket).Message != "" {
		t.Fatal("missing message changed")
	}
}
