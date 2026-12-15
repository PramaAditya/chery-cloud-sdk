package cherysdk

import (
	"context"
	"fmt"
	"regexp"
	"time"
)

type TripParams struct {
	searchDate  string // yyyy-MM-dd
	switchState int    // 行程开关 0=关闭 1=开启
}

func (c *Client) tripRecord(ctx context.Context, vin, kind string, params TripParams) (any, error) {
	car, platform, err := c.tripVehicle(ctx, vin)
	if err != nil {
		return nil, err
	}
	body := map[string]any{"vin": car["vin"]}
	if platform == "0" {
		path := map[string]string{"switchData": "/asd/v1/vehicle/drive/record/state", "lastTime": "/asd/v1/vehicle/drive/record/last", "lastTimeDetailed": "/asd/v1/vehicle/drive/record/last/detail", "records": "/asd/v1/vehicle/drive/record"}[kind]
		if path == "" {
			return nil, fmt.Errorf("trip operation is not supported for NTSP platform=0")
		}
		return c.native(ctx, path, body, "000000")
	}
	if kind == "records" {
		return nil, fmt.Errorf("trip week list requires NTSP platform=0")
	}
	if kind == "switchData" {
		if err = c.ensureSDK(ctx); err != nil {
			return nil, err
		}
		user := text(c.session.SDK["dtspUserId"])
		if user == "" {
			return nil, fmt.Errorf("SDK session has no dtspUserId")
		}
		body["userId"] = user
	} else if kind == "oneDay" {
		if params.searchDate == "" {
			return nil, fmt.Errorf("onDay kind requires searchDate")
		}
		body["searchDate"] = params.searchDate
	} else if kind == "switchOperate" {
		if err = c.ensureSDK(ctx); err != nil {
			return nil, err
		}
		user := text(c.session.SDK["dtspUserId"])
		if user == "" {
			return nil, fmt.Errorf("SDK session has no dtspUserId")
		}
		body["userId"] = user
		body["switchState"] = params.switchState
	}
	return c.dtsp(ctx, "/cheryAppData/vehicleTripRecord/"+kind, body)
}

// Keep trip platform parsing scoped to these adapters, including JSON numbers
// such as 0.0/1.0, without changing other vehicle APIs' platform interpretation.
func (c *Client) tripVehicle(ctx context.Context, vin string) (map[string]any, string, error) {
	cars, err := c.Vehicles(ctx)
	if err != nil {
		return nil, "", err
	}
	var selected map[string]any
	matches := 0
	for _, car := range cars {
		if vin == "" || car["vin"] == vin {
			selected = car
			matches++
		}
	}
	if matches != 1 {
		return nil, "", fmt.Errorf("select one bound vehicle by VIN")
	}
	actual, ok := selected["vin"].(string)
	if !ok || !regexp.MustCompile(`^[A-HJ-NPR-Z0-9]{17}$`).MatchString(actual) {
		return nil, "", fmt.Errorf("invalid VIN")
	}
	value := selected["platform"]
	platform := ""
	if source, ok := value.(string); ok {
		platform = source
	} else if code := capabilityCode(value); code != nil {
		platform = *code
	}
	if platform != "0" && platform != "1" {
		return nil, "", fmt.Errorf("trip helpers require NTSP platform=0 or DTSP platform=1")
	}
	return selected, platform, nil
}

// TripRecordState reads settings without changing recording or location switches.
func (c *Client) TripRecordState(ctx context.Context, vin string) (any, error) {
	return c.tripRecord(ctx, vin, "switchData", TripParams{})
}
func (c *Client) LastTrip(ctx context.Context, vin string) (any, error) {
	return c.tripRecord(ctx, vin, "lastTime", TripParams{})
}

// LastTripDetail returns raw detail including sensitive coordinate points.
func (c *Client) LastTripDetail(ctx context.Context, vin string) (any, error) {
	return c.tripRecord(ctx, vin, "lastTimeDetailed", TripParams{})
}

// TripRecords reads the raw NTSP week list without changing recording settings.
func (c *Client) TripRecords(ctx context.Context, vin string) (any, error) {
	return c.tripRecord(ctx, vin, "records", TripParams{})
}

// OneDayTrips reads trips for one calendar date in yyyy-MM-dd format.
func (c *Client) OneDayTrips(ctx context.Context, vin, searchDate string) (any, error) {
	date, err := time.Parse("2006-01-02", searchDate)
	if err != nil || date.Format("2006-01-02") != searchDate {
		return nil, fmt.Errorf("searchDate must be a valid yyyy-MM-dd date")
	}
	return c.tripRecord(ctx, vin, "oneDay", TripParams{searchDate: searchDate})
}

// SwitchOperate explicitly changes trip recording: 0 disables it, 1 enables it.
// This is a write operation and is never called by a trip query.
func (c *Client) SwitchOperate(ctx context.Context, vin string, switchState int) (any, error) {
	if switchState != 0 && switchState != 1 {
		return nil, fmt.Errorf("switchState must be 0 or 1")
	}
	return c.tripRecord(ctx, vin, "switchOperate", TripParams{switchState: switchState})
}
