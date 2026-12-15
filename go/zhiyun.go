package cherysdk

import (
	"bytes"
	"context"
	"crypto/rand"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"regexp"
	"sync"
	"time"
)

const ZhiyunEndpoint = "https://cloudrivechery.mychery.com/cheryT15/app/command.do"

type ZhiyunSession struct {
	DeviceID string `json:"device_id"`
	GlobalID string `json:"global_id"`
}

func (ZhiyunSession) String() string   { return "ZhiyunSession(<redacted>)" }
func (ZhiyunSession) GoString() string { return "ZhiyunSession(<redacted>)" }

type ZhiyunTicket struct {
	VIN         string `json:"vin"`
	Sequence    string `json:"sequence"`
	Instruction string `json:"instruction"`
}

func (ZhiyunTicket) String() string   { return "ZhiyunTicket(<redacted>)" }
func (ZhiyunTicket) GoString() string { return "ZhiyunTicket(<redacted>)" }

type ZhiyunReceipt struct {
	Status, Result, Message string
	State                   map[string]any
}
type ZhiyunError struct{ Kind, Code, ServerMessage string }

func (e *ZhiyunError) Error() string { return fmt.Sprintf("Zhiyun %s (%s)", e.Kind, e.Code) }
func zyError(kind string) error      { return &ZhiyunError{Kind: kind} }

type ZhiyunCommand struct {
	Action                        string
	Minutes, Temperature, AirType int
	SunroofType                   *int
}

func (c ZhiyunCommand) Wire() (string, map[string]any, error) {
	simple := map[string]struct {
		code, key string
		value     int
	}{"lock": {"1104", "0002", 0}, "unlock": {"1104", "0002", 1}, "engine_off": {"1103", "0002", 0}, "trunk_unlock": {"1106", "0002", 1}, "window_open": {"1107", "3011", 3}, "window_vent": {"1107", "3011", 1}, "window_close": {"1107", "3011", 0}, "electric_tailgate_open": {"1108", "3023", 1}, "electric_tailgate_close": {"1108", "3023", 0}}
	if c.Action == "find_car" {
		return "1101", map[string]any{}, nil
	}
	if v, ok := simple[c.Action]; ok {
		return v.code, map[string]any{v.key: v.value}, nil
	}
	if c.Action == "engine_on" || c.Action == "air_on" || c.Action == "air_temp" {
		if c.Minutes != 5 && c.Minutes != 10 && c.Minutes != 15 {
			return "", nil, zyError("invalid_input")
		}
		if c.Action == "engine_on" {
			return "1103", map[string]any{"0002": 1, "300D": c.Minutes}, nil
		}
	}
	if c.Action == "air_on" || c.Action == "air_temp" || c.Action == "air_off" {
		if c.AirType != 1 {
			return "", nil, zyError("unsupported_air_type")
		}
		if c.Action == "air_off" {
			return "1105", map[string]any{"0002": 0, "3010": 1, "3001": 0}, nil
		}
		if c.Temperature < 16 || c.Temperature > 32 {
			return "", nil, zyError("invalid_input")
		}
		return "1105", map[string]any{"0002": 1, "3010": 1, "3001": c.Temperature * 10, "300D": c.Minutes}, nil
	}
	roof, ok := map[string]int{"sunroof_open": 1, "sunroof_vent": 2, "sunroof_close": 0}[c.Action]
	if ok {
		p := map[string]any{"3017": roof, "3025": 11}
		if c.SunroofType != nil {
			if *c.SunroofType != 0 && *c.SunroofType != 1 {
				return "", nil, zyError("invalid_input")
			}
			p["3026"] = *c.SunroofType
		}
		return "1109", p, nil
	}
	return "", nil, zyError("unsupported_command")
}

type ZhiyunCredential struct {
	Mode string
	PIN  string
}

func (ZhiyunCredential) String() string   { return "ZhiyunCredential(<redacted>)" }
func (ZhiyunCredential) GoString() string { return "ZhiyunCredential(<redacted>)" }

// ZhiyunClient never resubmits a control. Persist an in-flight marker before Submit.
type ZhiyunClient struct {
	mu      sync.Mutex
	session ZhiyunSession
	http    HTTPDoer
	blocked bool
	ticket  *ZhiyunTicket
}

func NewZhiyunClient(session ZhiyunSession, transport HTTPDoer) (*ZhiyunClient, error) {
	if session.DeviceID == "" {
		b := make([]byte, 16)
		if _, e := rand.Read(b); e != nil {
			return nil, e
		}
		session.DeviceID = hex.EncodeToString(b)
	}
	if transport == nil {
		transport = &http.Client{Timeout: 65 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	}
	return &ZhiyunClient{session: session, http: transport}, nil
}
func (*ZhiyunClient) String() string { return "ZhiyunClient(<redacted>)" }
func (c *ZhiyunClient) ExportSession() ZhiyunSession {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.session
}
func (c *ZhiyunClient) OutstandingTicket() *ZhiyunTicket {
	c.mu.Lock()
	defer c.mu.Unlock()
	if c.ticket == nil {
		return nil
	}
	t := *c.ticket
	return &t
}
func (c *ZhiyunClient) RestoreTicket(t ZhiyunTicket) error {
	c.mu.Lock()
	defer c.mu.Unlock()
	if c.blocked {
		return zyError("unresolved")
	}
	if t.VIN == "" || t.Sequence == "" {
		return zyError("invalid_input")
	}
	c.ticket = &t
	c.blocked = true
	return nil
}
func (c *ZhiyunClient) AcknowledgeVehicleChecked() {
	c.mu.Lock()
	defer c.mu.Unlock()
	c.blocked = false
	c.ticket = nil
}
func (c *ZhiyunClient) call(ctx context.Context, service string, data map[string]any, auth bool) (map[string]any, error) {
	if !auth && c.session.GlobalID == "" {
		return nil, zyError("authentication")
	}
	global := c.session.GlobalID
	if auth {
		global = ""
	}
	b := make([]byte, 16)
	if _, e := rand.Read(b); e != nil {
		return nil, e
	}
	wire := map[string]any{"requestId": hex.EncodeToString(b), "version": "0300", "businessId": "100", "globalId": global, "serviceType": service, "data": data}
	body, e := json.Marshal(wire)
	if e != nil {
		return nil, e
	}
	ctx, cancel := context.WithTimeout(ctx, 65*time.Second)
	defer cancel()
	req, e := http.NewRequestWithContext(ctx, "POST", ZhiyunEndpoint, bytes.NewReader(body))
	if e != nil {
		return nil, e
	}
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("Accept", "application/json")
	req.Header.Set("User-Agent", "Android Device")
	r, e := c.http.Do(req)
	if e != nil {
		return nil, zyError("transport")
	}
	defer r.Body.Close()
	if r.StatusCode != 200 {
		return nil, &ZhiyunError{Kind: "http", Code: fmt.Sprint(r.StatusCode)}
	}
	var v map[string]any
	if e = json.NewDecoder(io.LimitReader(r.Body, 8*1024*1024)).Decode(&v); e != nil {
		return nil, zyError("protocol")
	}
	code, ok := v["resultCode"].(string)
	if !ok || code == "" {
		return nil, zyError("protocol")
	}
	if code != "0200" {
		if code == "0406" {
			c.session.GlobalID = ""
		}
		msg, _ := v["resultMsg"].(string)
		return nil, &ZhiyunError{"service", code, msg}
	}
	return v, nil
}
func zyText(v any) string {
	if v == nil {
		return ""
	}
	return fmt.Sprint(v)
}
func zyObject(v any) map[string]any { m, _ := v.(map[string]any); return m }

var zyPhone = regexp.MustCompile(`^[0-9]{11}$`)
var zyCode = regexp.MustCompile(`^[0-9]{4,8}$`)
var zyPIN = regexp.MustCompile(`^[0-9]+$`)
var zyVIN = regexp.MustCompile(`^[A-HJ-NPR-Z0-9]{17}$`)

func (c *ZhiyunClient) SendLoginCode(ctx context.Context, phone string) error {
	c.mu.Lock()
	defer c.mu.Unlock()
	if !zyPhone.MatchString(phone) {
		return zyError("invalid_input")
	}
	_, e := c.call(ctx, "920", map[string]any{"appName": "0", "telephone": phone, "type": "7"}, true)
	return e
}
func (c *ZhiyunClient) SendDeviceCode(ctx context.Context, phone string) error {
	c.mu.Lock()
	defer c.mu.Unlock()
	if !zyPhone.MatchString(phone) {
		return zyError("invalid_input")
	}
	_, e := c.call(ctx, "107", map[string]any{"appName": "0", "loginName": phone, "loginMethod": "2"}, true)
	return e
}
func (c *ZhiyunClient) VerifyDevice(ctx context.Context, phone, code string) error {
	c.mu.Lock()
	defer c.mu.Unlock()
	if !zyPhone.MatchString(phone) || !zyCode.MatchString(code) {
		return zyError("invalid_input")
	}
	_, e := c.call(ctx, "108", map[string]any{"appName": "0", "loginName": phone, "loginMethod": "2", "deviceId": c.session.DeviceID, "validateCode": code}, true)
	return e
}
func (c *ZhiyunClient) Login(ctx context.Context, phone, code string) error {
	c.mu.Lock()
	defer c.mu.Unlock()
	if !zyPhone.MatchString(phone) || !zyCode.MatchString(code) {
		return zyError("invalid_input")
	}
	c.session.GlobalID = ""
	if _, e := c.call(ctx, "921", map[string]any{"telephone": phone, "type": "7", "validateCode": code}, true); e != nil {
		return e
	}
	v, e := c.call(ctx, "105", map[string]any{"telephone": phone, "validateCode": code, "appName": "0", "appType": "0", "deviceId": c.session.DeviceID, "token": c.session.DeviceID}, true)
	if e != nil {
		return e
	}
	id, ok := v["globalId"].(string)
	if !ok || id == "" {
		return zyError("protocol")
	}
	c.session.GlobalID = id
	return nil
}
func (c *ZhiyunClient) vehicles(ctx context.Context) ([]map[string]any, error) {
	v, e := c.call(ctx, "900", map[string]any{}, false)
	if e != nil {
		return nil, e
	}
	list, ok := zyObject(v["data"])["vehicleList"].([]any)
	if !ok {
		return nil, zyError("protocol")
	}
	out := make([]map[string]any, 0, len(list))
	for _, v := range list {
		m := zyObject(v)
		if m == nil {
			return nil, zyError("protocol")
		}
		out = append(out, m)
	}
	return out, nil
}
func (c *ZhiyunClient) Vehicles(ctx context.Context) ([]map[string]any, error) {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.vehicles(ctx)
}

// TripRecords reads the OEM trip tree for an explicitly selected, uniquely bound
// VIN. searchDateId is an opaque OEM cursor; an empty string requests the initial tree.
func (c *ZhiyunClient) TripRecords(ctx context.Context, vin, searchDateId string) (map[string]any, error) {
	if !zyVIN.MatchString(vin) || len(searchDateId) > 128 {
		return nil, zyError("invalid_input")
	}
	for i := range searchDateId {
		if searchDateId[i] < 33 || searchDateId[i] > 126 {
			return nil, zyError("invalid_input")
		}
	}
	c.mu.Lock()
	defer c.mu.Unlock()
	cars, e := c.vehicles(ctx)
	if e != nil {
		return nil, e
	}
	matches := 0
	for _, car := range cars {
		if car["vin"] == vin {
			matches++
		}
	}
	if matches != 1 {
		return nil, zyError("invalid_input")
	}
	value, e := c.call(ctx, "973", map[string]any{"vin": vin, "searchDateId": searchDateId}, false)
	if e != nil {
		return nil, e
	}
	data, ok := value["data"].(map[string]any)
	if !ok || data == nil {
		return nil, zyError("protocol")
	}
	dates, ok := data["dateList"].([]any)
	if !ok {
		return nil, zyError("protocol")
	}
	for _, rawDay := range dates {
		day, ok := rawDay.(map[string]any)
		if !ok || day == nil {
			return nil, zyError("protocol")
		}
		if rawTrips := day["list"]; rawTrips != nil {
			trips, ok := rawTrips.([]any)
			if !ok {
				return nil, zyError("protocol")
			}
			for _, rawTrip := range trips {
				if trip, ok := rawTrip.(map[string]any); !ok || trip == nil {
					return nil, zyError("protocol")
				}
			}
		}
	}
	return data, nil
}
func (c *ZhiyunClient) VehicleState(ctx context.Context, vin string) (map[string]any, error) {
	c.mu.Lock()
	defer c.mu.Unlock()
	if vin == "" {
		return nil, zyError("invalid_input")
	}
	v, e := c.call(ctx, "911", map[string]any{"vin": vin}, false)
	if e != nil {
		return nil, e
	}
	m := zyObject(v["data"])
	if m == nil {
		return nil, zyError("protocol")
	}
	return m, nil
}
func (c *ZhiyunClient) Submit(ctx context.Context, command ZhiyunCommand, vin string, credential ZhiyunCredential) (ZhiyunTicket, error) {
	c.mu.Lock()
	defer c.mu.Unlock()
	none := ZhiyunTicket{}
	if c.blocked {
		return none, zyError("unresolved")
	}
	code, paras, e := command.Wire()
	if e != nil {
		return none, e
	}
	d := map[string]any{"vin": vin, "instruction": code, "paras": paras}
	switch credential.Mode {
	case "native_passwordless":
		d["passwordType"] = "2"
	case "numeric_pin":
		if !zyPIN.MatchString(credential.PIN) {
			return none, zyError("invalid_input")
		}
		h := sha256.Sum256([]byte(credential.PIN))
		d["passwordType"] = "0"
		d["safePasswd"] = base64.StdEncoding.EncodeToString([]byte(hex.EncodeToString(h[:])))
	default:
		return none, zyError("invalid_input")
	}
	cars, e := c.vehicles(ctx)
	if e != nil {
		return none, e
	}
	found := false
	for _, car := range cars {
		if vin != "" && zyText(car["vin"]) == vin {
			found = true
		}
	}
	if !found {
		return none, zyError("invalid_input")
	}
	c.blocked = true
	v, e := c.call(ctx, "970", d, false)
	if e != nil {
		if z, ok := e.(*ZhiyunError); ok && z.Kind == "service" {
			c.blocked = false
			return none, e
		}
		return none, zyError("uncertain")
	}
	data := zyObject(v["data"])
	seq, ok := data["seq"].(string)
	if zyText(data["result"]) != "1" || !ok || seq == "" {
		return none, zyError("uncertain")
	}
	t := ZhiyunTicket{vin, seq, code}
	c.ticket = &t
	return t, nil
}
func (c *ZhiyunClient) Receipt(ctx context.Context, t ZhiyunTicket) (ZhiyunReceipt, error) {
	c.mu.Lock()
	defer c.mu.Unlock()
	v, e := c.call(ctx, "911", map[string]any{"vin": t.VIN}, false)
	if e != nil {
		return ZhiyunReceipt{}, e
	}
	d := zyObject(v["data"])
	if d == nil {
		return ZhiyunReceipt{}, zyError("protocol")
	}
	r := ZhiyunReceipt{Status: "pending", State: d}
	if zyText(d["vin"]) == t.VIN && zyText(d["seq"]) == t.Sequence {
		r.Result = zyText(d["result"])
		r.Message = zyText(d["msg"])
		switch r.Result {
		case "0":
			r.Status = "succeeded"
		case "1":
			r.Status = "failed"
		case "5":
			r.Status = "requires_vehicle_confirmation"
		case "4":
			if t.Instruction == "1109" && zyText(d["hasAsy"]) == "0" {
				r.Status = "requires_vehicle_confirmation"
			}
		}
	}
	if c.ticket != nil && *c.ticket == t && (r.Status == "succeeded" || r.Status == "failed") {
		c.blocked = false
		c.ticket = nil
	}
	return r, nil
}
func (c *ZhiyunClient) WaitForReceipt(ctx context.Context, t ZhiyunTicket, deadline, interval time.Duration) (ZhiyunReceipt, error) {
	if deadline <= 0 || interval < time.Second {
		return ZhiyunReceipt{}, zyError("invalid_input")
	}
	ctx, cancel := context.WithTimeout(ctx, deadline)
	defer cancel()
	for {
		r, e := c.Receipt(ctx, t)
		if e != nil {
			return r, e
		}
		if r.Status != "pending" {
			return r, nil
		}
		timer := time.NewTimer(interval)
		select {
		case <-ctx.Done():
			timer.Stop()
			return r, zyError("deadline")
		case <-timer.C:
		}
	}
}
