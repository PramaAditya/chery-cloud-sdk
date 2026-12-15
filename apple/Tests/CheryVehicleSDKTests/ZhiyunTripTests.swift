import Foundation
import XCTest
@testable import CheryVehicleSDK

private struct ZhiyunTripCall: Sendable {
  let method: String, url: URL, headers: [String:String], body: JSON, timeout: TimeInterval
}
private actor ZhiyunTripHTTP: HTTPTransport {
  enum Reply: Sendable { case response(HTTPResponse), transportError }
  private var replies: [Reply]
  private var calls: [ZhiyunTripCall] = []
  init(_ replies: [Reply]) { self.replies = replies }
  func snapshot() -> [ZhiyunTripCall] { calls }
  func request(method: String, url: URL, headers: [String:String], body: String?, timeout: TimeInterval) async throws -> HTTPResponse {
    calls.append(.init(method:method,url:url,headers:headers,body:try JSON.parse(body!),timeout:timeout))
    guard !replies.isEmpty else { throw CheryError.transport }
    switch replies.removeFirst() { case .response(let response): return response; case .transportError: throw CheryError.transport }
  }
}
final class ZhiyunTripTests: XCTestCase {
  private func vector() throws -> JSON { try JSON.parse(String(contentsOf:Bundle.module.url(forResource:"trip_vectors",withExtension:"json")!)) }
  private func reply(_ value: JSON) throws -> ZhiyunTripHTTP.Reply { .response(.init(status:200,body:try value.compact())) }
  private func success(_ data: JSON) throws -> ZhiyunTripHTTP.Reply { try reply(.object(["resultCode":.string("0200"),"data":data])) }
  private func vehicles(_ rows: [JSON]) throws -> ZhiyunTripHTTP.Reply { try success(.object(["vehicleList":.array(rows)])) }
  private func client(_ http: ZhiyunTripHTTP, _ vector: JSON) -> ZhiyunClient {
    .init(session:.init(deviceID:"synthetic-trip-device",globalID:vector["zhiyun"]["global_id"].text),transport:http)
  }
  func testSharedTripRequestsCurrentBindingAndOriginalData() async throws {
    let v = try vector(), z = v["zhiyun"], vin = v["vin"].text
    for request in [z["default_request"],z["cursor_request"]] {
      let http = ZhiyunTripHTTP(try [vehicles([z["vehicle"]]),success(z["data"])])
      let client = client(http,v)
      let initial = await http.snapshot(); XCTAssertTrue(initial.isEmpty)
      let result: JSON
      if request["searchDateId"] == .string("") { result = try await client.tripRecords(vin:vin) }
      else { result = try await client.tripRecords(vin:vin,searchDateId:request["searchDateId"].text) }
      XCTAssertEqual(result,z["data"])
      XCTAssertNil(result.object?["globalId"])
      let calls = await http.snapshot(); XCTAssertEqual(calls.count,2)
      XCTAssertEqual(calls.map{$0.body["serviceType"]},[.string("900"),.string("973")])
      XCTAssertEqual(calls[0].body["data"],.object([:])); XCTAssertEqual(calls[1].body["data"],request)
      XCTAssertEqual(Set(calls[1].body.object!.keys),["requestId","version","businessId","globalId","serviceType","data"])
      XCTAssertNotEqual(calls[0].body["requestId"],calls[1].body["requestId"])
      for call in calls {
        XCTAssertEqual(call.method,"POST"); XCTAssertEqual(call.url.absoluteString,"https://cloudrivechery.mychery.com/cheryT15/app/command.do")
        XCTAssertEqual(call.headers,["Content-Type":"application/json","Accept":"application/json","User-Agent":"Android Device"])
        XCTAssertEqual(call.timeout,65); XCTAssertEqual(call.body["version"],.string("0300")); XCTAssertEqual(call.body["businessId"],.string("100"))
        XCTAssertEqual(call.body["globalId"],z["global_id"])
        XCTAssertNotNil(call.body["requestId"].text.range(of:"^[a-fA-F0-9]{32}$",options:.regularExpression))
      }
    }
  }
  func testStrictVINAndCursorValidationBeforeAnyHTTP() async throws {
    let v = try vector(), http = ZhiyunTripHTTP([]), client = client(http,v)
    for vin in ["",v["vin"].text.lowercased(),String(repeating:"A",count:16),String(repeating:"A",count:18),"LAAAAAAAAAAAAAAAI","LAAAAAAAAAAAAAAAQ","LAAAAAAAAAAAAAAAO","LAAAAAAAAAAAAAAAé"] {
      do { _ = try await client.tripRecords(vin:vin); XCTFail("Expected invalid VIN") } catch CheryError.invalidInput {}
    }
    for cursor in ["space cursor","\n","\u{7f}","é",String(repeating:"x",count:129)] {
      do { _ = try await client.tripRecords(vin:v["vin"].text,searchDateId:cursor); XCTFail("Expected invalid cursor") } catch CheryError.invalidInput {}
    }
    let calls = await http.snapshot(); XCTAssertTrue(calls.isEmpty)
    let restored = await client.exportSession()
    let another = ZhiyunClient(session:restored,transport:http)
    let empty = await http.snapshot(); XCTAssertTrue(empty.isEmpty)
    _ = await another.exportSession()
  }
  func testMissingDuplicateAndMalformedVehicleListsStopBefore973() async throws {
    let v = try vector(), car = v["zhiyun"]["vehicle"], vin = v["vin"].text
    for rows in [[],[.object(["vin":.string("LVVTEST0000000002")])],[car,car]] as [[JSON]] {
      let http = ZhiyunTripHTTP(try [vehicles(rows)]), client = client(http,v)
      do { _ = try await client.tripRecords(vin:vin); XCTFail() } catch CheryError.invalidInput {}
      let calls = await http.snapshot(); XCTAssertEqual(calls.map{$0.body["serviceType"].text},["900"])
    }
    for data in [JSON.null,.array([]),.object([:]),.object(["vehicleList":.null]),.object(["vehicleList":.object([:])]),.object(["vehicleList":.array([.null])])] {
      let http = ZhiyunTripHTTP(try [success(data)]), client = client(http,v)
      do { _ = try await client.tripRecords(vin:vin); XCTFail() } catch CheryError.protocolError {}
      let calls = await http.snapshot(); XCTAssertEqual(calls.count,1)
    }
  }
  func testEmptyOptionalListsAndOpaquePointsRemainUnchanged() async throws {
    let v = try vector(), z = v["zhiyun"]
    var optionalPoints: [JSON] = []
    for points in [JSON.null,.string("opaque-points"),.object(["native":.number(7)]),.number(0),.bool(false)] {
      optionalPoints.append(.object(["dateList":.array([.object(["list":.array([.object(["points":points])])])])]))
    }
    for data in [z["valid_empty_data"],z["valid_optional_lists"]]+optionalPoints {
      var car = z["vehicle"].object!; car["is_tracks_open"] = .string("0"); car["tripSwitchStatus"] = .string("0")
      let http = ZhiyunTripHTTP(try [vehicles([.object(car)]),success(data)]), client = client(http,v)
      let result = try await client.tripRecords(vin:v["vin"].text,searchDateId:String(repeating:"x",count:128))
      XCTAssertEqual(result,data)
      let calls = await http.snapshot(); XCTAssertEqual(calls.map{$0.body["serviceType"].text},["900","973"])
    }
  }
  func testSharedMalformedTripStructuresAreProtocolErrors() async throws {
    let v = try vector(), z = v["zhiyun"]
    for malformed in z["malformed_data"].array! {
      let http = ZhiyunTripHTTP(try [vehicles([z["vehicle"]]),success(malformed)]), client = client(http,v)
      do { _ = try await client.tripRecords(vin:v["vin"].text); XCTFail() } catch CheryError.protocolError {}
      let calls = await http.snapshot(); XCTAssertEqual(calls.count,2)
    }
  }
  func testBusinessErrorsAnd0406ClearSessionWithoutRetry() async throws {
    let v = try vector(), z = v["zhiyun"]
    for code in ["0204","0838","0406"] {
      for failureAt in [0,1] {
        let error = try reply(.object(["resultCode":.string(code),"resultMsg":.string("synthetic trip refusal")]))
        let http = ZhiyunTripHTTP(try (failureAt == 0 ? [] : [vehicles([z["vehicle"]])])+[error]), client = client(http,v)
        do { _ = try await client.tripRecords(vin:v["vin"].text); XCTFail() }
        catch ZhiyunError.service(let actual,let message) { XCTAssertEqual(actual,code); XCTAssertEqual(message,"synthetic trip refusal") }
        let calls = await http.snapshot(); XCTAssertEqual(calls.count,failureAt+1)
        let session = await client.exportSession(); XCTAssertEqual(session.globalID,code == "0406" ? "" : z["global_id"].text)
        if code == "0406" {
          do { _ = try await client.tripRecords(vin:v["vin"].text); XCTFail() } catch CheryError.authentication {}
          let after = await http.snapshot(); XCTAssertEqual(after.count,calls.count)
        }
      }
    }
  }
  func testTransportHTTPAndMalformedEnvelopeNeverRetry() async throws {
    let v = try vector(), z = v["zhiyun"]
    let bad: [ZhiyunTripHTTP.Reply] = [.transportError,.response(.init(status:503,body:"")),.response(.init(status:200,body:"not-json")),.response(.init(status:200,body:"[]")),.response(.init(status:200,body:"{\"data\":{}}"))]
    for failure in bad {
      for failureAt in [0,1] {
        let http = ZhiyunTripHTTP(try (failureAt == 0 ? [] : [vehicles([z["vehicle"]])])+[failure]), client = client(http,v)
        do { _ = try await client.tripRecords(vin:v["vin"].text); XCTFail() } catch {}
        let calls = await http.snapshot(); XCTAssertEqual(calls.count,failureAt+1)
        XCTAssertTrue(calls.allSatisfy{["900","973"].contains($0.body["serviceType"].text)})
      }
    }
    let http = ZhiyunTripHTTP([]), client = ZhiyunClient(session:.init(deviceID:"synthetic-trip-device"),transport:http)
    do { _ = try await client.tripRecords(vin:v["vin"].text); XCTFail() } catch CheryError.authentication {}
    let calls = await http.snapshot(); XCTAssertTrue(calls.isEmpty)
  }
  func testEveryExplicitReadRechecksBindingWithoutCachingTrips() async throws {
    let v = try vector(), z = v["zhiyun"]
    let http = ZhiyunTripHTTP(try [vehicles([z["vehicle"]]),success(z["data"]),vehicles([])]), client = client(http,v)
    _ = try await client.tripRecords(vin:v["vin"].text)
    do { _ = try await client.tripRecords(vin:v["vin"].text); XCTFail() } catch CheryError.invalidInput {}
    let calls = await http.snapshot(); XCTAssertEqual(calls.map{$0.body["serviceType"].text},["900","973","900"])
  }
}
