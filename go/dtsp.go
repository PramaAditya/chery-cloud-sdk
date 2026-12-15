package cherysdk

import (
	"context"
	"crypto/sha256"
	"encoding/base64"
	"errors"
	"fmt"
	"sort"
	"strconv"
	"strings"
	"time"
)

const dtspBase = "https://cloudrivechery.mychery.com:443"
const dtspAppID = "356309228802482809"
const dtspSecret = "Zm4LAgCQ1ArUG0lJD1RGxDSj1Q4x3ZiRYUaxgCypOCtt4dV48ruIgXJfZQSi3AKk"

func dtspEnvelope(body map[string]any, requestID, appID, secret string) (map[string]any, error) {
	raw, e := compact(body)
	if e != nil {
		return nil, e
	}
	out := map[string]any{"appId": appID, "data": string(raw), "requestId": requestID, "version": "0100"}
	keys := []string{"appId", "data", "requestId", "version"}
	sort.Strings(keys)
	var s strings.Builder
	for _, k := range keys {
		s.WriteString(k + "=" + text(out[k]) + "&")
	}
	s.WriteString("secretKey=" + secret)
	digest := sha256.Sum256([]byte(s.String()))
	out["sign"] = strings.ToUpper(base64.StdEncoding.EncodeToString(digest[:]))
	return out, nil
}
func (c *Client) dtsp(ctx context.Context, path string, body map[string]any) (any, error) {
	if e := c.ensureSDK(ctx); e != nil {
		return nil, e
	}
	uid := text(c.session.SDK["dtspUserId"])
	if uid == "" {
		return nil, fmt.Errorf("no DTSP userId")
	}
	id, e := nonce()
	if e != nil {
		return nil, e
	}
	n, e := nonce()
	if e != nil {
		return nil, e
	}
	appID, secret, base := c.cfg.DTSPAppID, c.cfg.DTSPSecret, c.cfg.DTSPBase
	envelope, e := dtspEnvelope(body, id, appID, secret)
	if e != nil {
		return nil, e
	}
	raw, e := compact(envelope)
	if e != nil {
		return nil, e
	}
	v, e := c.request(ctx, "POST", strings.TrimRight(base, "/")+path, map[string]string{"Content-Type": "application/json", "userId": uid, "access_token": text(c.session.SDK["sdk_token"]), "timestamp": strconv.FormatInt(time.Now().UnixMilli(), 10), "nonce": n}, raw)
	if e != nil {
		return nil, e
	}
	if text(v["resultCode"]) != "200" {
		return nil, &BusinessError{Code: text(v["resultCode"]), Operation: path, ServerMessage: text(v["resultMessage"])}
	}
	b := v["data"]
	if s, ok := b.(string); ok {
		if strings.TrimSpace(s) == "" {
			return nil, nil
		}
		var parsed any
		if e = decode([]byte(s), &parsed); e != nil {
			return nil, fmt.Errorf("invalid DTSP data")
		}
		return parsed, nil
	}
	return b, nil
}

func dtspControl(action string, p map[string]any) (string, map[string]any, error) {
	suffix := ""
	mapping := map[string]string{}
	out := map[string]any{}
	switch {
	case action == "lock" || action == "unlock":
		suffix = "doorState"
		mapping = map[string]string{"lockType": "doorState"}
	case action == "engine" || strings.HasPrefix(action, "engine_"):
		suffix = "engineState"
		mapping = map[string]string{"controlType": "engineState", "times": "engineTime"}
	case action == "window" || strings.HasPrefix(action, "window_"):
		if len(p) != 1 {
			return "", nil, fmt.Errorf("DTSP individual windows unsupported")
		}
		v, ok := map[string]string{"0": "0", "1": "3", "2": "1", "3": "2"}[text(p["controlType"])]
		if !ok {
			return "", nil, fmt.Errorf("invalid DTSP window mode")
		}
		return "/cheryAppControl/vehicleRemoteControl/vehicleCommand/windowState", map[string]any{"windowState": v}, nil
	case action == "tailgate" || strings.HasPrefix(action, "tailgate_"):
		suffix = "liftgateOperateState"
		mapping = map[string]string{"controlType": "liftgateOperateState"}
	case action == "find_car":
		if len(p) != 1 || text(p["controlType"]) != "3" {
			return "", nil, fmt.Errorf("DTSP supports combined find-car only")
		}
		return "/cheryAppControl/vehicleRemoteControl/vehicleCommand/findCar", out, nil
	case action == "seat":
		suffix = "airState"
		mapping = map[string]string{"times": "airTime", "mSeatHeating": "dSeatHeatingState", "pSeatHeating": "pSeatHeatingState", "mSeatAiry": "dSeatVentilateState", "pSeatAiry": "pSeatVentilateState", "blSeatHeating": "lSeatHeatingState2", "brSeatHeating": "rSeatHeatingState2", "bmSeatHeating": "mSeatHeatingState2", "blSeatAiry": "lSeatVentilateState2", "brSeatAiry": "rSeatVentilateState2", "bmSeatAiry": "mSeatVentilateState2"}
		if len(p) == 0 || (len(p) == 1 && p["times"] != nil) {
			return "", nil, fmt.Errorf("DTSP seat requires at least one seat intent")
		}
	case action == "air":
		suffix = "airState"
		mapping = map[string]string{"airType": "airType", "airControlType": "airState", "temperature": "airTemperature", "times": "airTime", "airPurControlType": "airPurification", "frontDefrosting": "fWinHeatingState", "backDefrosting": "rWinHeatingState", "mSeatHeating": "dSeatHeatingState", "pSeatHeating": "pSeatHeatingState", "mSeatAiry": "dSeatVentilateState", "pSeatAiry": "pSeatVentilateState", "blSeatHeating": "lSeatHeatingState2", "brSeatHeating": "rSeatHeatingState2", "bmSeatHeating": "mSeatHeatingState2", "blSeatAiry": "lSeatVentilateState2", "brSeatAiry": "rSeatVentilateState2", "bmSeatAiry": "mSeatVentilateState2"}
	default:
		return "", nil, fmt.Errorf("control is not adapted for DTSP")
	}
	for k, v := range p {
		dest, ok := mapping[k]
		if !ok {
			return "", nil, fmt.Errorf("control field is not adapted for DTSP")
		}
		if (action == "air" || action == "seat") && k != "temperature" {
			if action == "seat" && k == "times" {
				switch v.(type) {
				case string, int, int64:
				default:
					return "", nil, fmt.Errorf("DTSP seat times must be canonical integer")
				}
			}
			s := text(v)
			n, e := strconv.Atoi(s)
			if e != nil || strconv.Itoa(n) != s {
				return "", nil, fmt.Errorf("DTSP air field requires canonical integer")
			}
			if action == "seat" && k == "times" && n <= 0 {
				return "", nil, fmt.Errorf("DTSP seat times must be positive")
			}
			if k == "airType" || k == "airControlType" {
				v = n
			} else {
				v = strconv.Itoa(n)
			}
		}
		if action == "seat" && k != "times" {
			grade, err := seatGrade(p[k], 3)
			if err != nil {
				return "", nil, err
			}
			v = strconv.Itoa(grade)
		}
		out[dest] = v
	}
	// A switch-only DTSP shutdown can be rejected with business code 401.
	if action == "air" && out["airState"] == 0 {
		if _, ok := out["airTemperature"]; !ok {
			out["airTemperature"] = "24"
		}
		if _, ok := out["airTime"]; !ok {
			out["airTime"] = "10"
		}
	}
	return "/cheryAppControl/vehicleRemoteControl/vehicleCommand/" + suffix, out, nil
}
func (c *Client) submitDTSP(ctx context.Context, car map[string]any, action string, params map[string]any) (Ticket, error) {
	path, p, e := dtspControl(action, params)
	if e != nil {
		return Ticket{}, e
	}
	if _, hasType := p["airType"]; action == "air" && p["airState"] == 0 && !hasType {
		if kind := text(car["airType"]); kind == "0" || kind == "1" {
			p["airType"], _ = strconv.Atoi(kind)
		}
	}
	if e = c.ensureSDK(ctx); e != nil {
		return Ticket{}, e
	}
	uid := text(c.session.SDK["dtspUserId"])
	if uid == "" {
		return Ticket{}, fmt.Errorf("no DTSP userId")
	}
	t := Ticket{VIN: text(car["vin"]), Action: action, Platform: 1}
	p["userId"] = uid
	p["vin"] = t.VIN
	b, e := c.dtsp(ctx, path, p)
	if e != nil {
		var business *BusinessError
		var he *HTTPError
		if errors.As(e, &business) || (errors.As(e, &he) && he.Status >= 400 && he.Status < 500) {
			return t, e
		}
		return t, &CommandUncertainError{t}
	}
	m, ok := b.(map[string]any)
	seq, seqOK := m["seq"].(string)
	if !ok || !seqOK || seq == "" {
		return t, &CommandUncertainError{t}
	}
	t.Seq = seq
	t.Accepted = true
	return t, nil
}
func parseDTSPResult(v any, t Ticket) Result {
	pending := Result{Status: "pending"}
	b, ok := v.(map[string]any)
	if !ok || t.Seq == "" || text(b["seq"]) != t.Seq || text(b["vin"]) != t.VIN {
		return pending
	}
	code := text(b["result"])
	if code == "" {
		return pending
	}
	message, _ := b["codeMsg"].(string)
	r := Result{Status: "pending", ResultCode: code, ResultTime: text(b["time"]), Message: message}
	if code == "0" {
		if text(b["asyncLater"]) == "1" || text(b["num"]) == "0" {
			r.Status = "intermediate"
		} else {
			r.Status = "success"
		}
	} else {
		if _, e := strconv.Atoi(code); e != nil {
			return pending
		}
		r.Status = "failed"
		r.Reasons, _ = b["codeList"].([]any)
	}
	return r
}
