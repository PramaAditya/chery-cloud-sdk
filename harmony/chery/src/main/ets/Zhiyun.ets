import { VehicleCapabilities } from './VehicleCapabilities';
import { ZhiyunResponses } from './ZhiyunResponses';
import { util } from '@kit.ArkTS';
import { cryptoFramework } from '@kit.CryptoArchitectureKit';
import { systemDateTime } from '@kit.BasicServicesKit';
import { HTTPTransport, NativeHTTPTransport, JsonObject, ProtocolCrypto, CheryError, object, str } from './Protocol';

export class ZhiyunError extends Error {
  kind: string; code: string; serverMessage: string;
  normalized(): JsonObject { return ZhiyunResponses.error(this.kind, this.code, this.serverMessage); }
  constructor(kind: string, code: string = '', serverMessage: string = '') { super('Zhiyun ' + kind + (code ? ' (' + code + ')' : '')); this.kind = kind; this.code = code; this.serverMessage = serverMessage; }
}
export class ZhiyunSession {
  deviceId: string = util.generateRandomUUID(true).replace(/-/g, '');
  globalId: string = '';
  toString(): string { return 'ZhiyunSession(<redacted>)'; }
  toJson(): string { return JSON.stringify({ 'protocol': 'zhiyun0300', 'version': 1, 'device_id': this.deviceId, 'global_id': this.globalId }); }
  static fromJson(text: string): ZhiyunSession {
    let d = object(JSON.parse(text) as Object);
    if (str(d['protocol']) !== 'zhiyun0300' || d['version'] !== 1 || !str(d['device_id']) || typeof d['global_id'] !== 'string') { throw new ZhiyunError('invalid_session'); }
    let s = new ZhiyunSession(); s.deviceId = str(d['device_id']); s.globalId = str(d['global_id']); return s;
  }
}
export class ZhiyunTicket {
  vin: string; sequence: string; instruction: string;
  constructor(vin: string, sequence: string, instruction: string) { this.vin = vin; this.sequence = sequence; this.instruction = instruction; }
  toString(): string { return 'ZhiyunTicket(<redacted>)'; }
  toJson(): string { return JSON.stringify({ 'vin': this.vin, 'sequence': this.sequence, 'instruction': this.instruction }); }
  static fromJson(text: string): ZhiyunTicket { let d = object(JSON.parse(text) as Object); return new ZhiyunTicket(str(d['vin']), str(d['sequence']), str(d['instruction'])); }
}
export class ZhiyunReceipt {
  normalized(): JsonObject { return ZhiyunResponses.receipt(this.status, this.result, this.message, this.state); }
  status: string; result: string; message: string; state: JsonObject;
  constructor(status: string, result: string, message: string, state: JsonObject) { this.status = status; this.result = result; this.message = message; this.state = state; }
}
export class ZhiyunWire {
  instruction: string; parameters: JsonObject;
  constructor(instruction: string, parameters: JsonObject) { this.instruction = instruction; this.parameters = parameters; }
}
export class ZhiyunCommand {
  action: string; minutes: number; temperature: number; airType: number; sunroofType?: number;
  constructor(action: string, minutes: number = 5, temperature: number = 24, airType: number = 1, sunroofType?: number) { this.action = action; this.minutes = minutes; this.temperature = temperature; this.airType = airType; this.sunroofType = sunroofType; }
  wire(): ZhiyunWire {
    let simple: Record<string, ZhiyunWire> = {
      'find_car': new ZhiyunWire('1101', {}), 'lock': new ZhiyunWire('1104', { '0002': 0 }), 'unlock': new ZhiyunWire('1104', { '0002': 1 }),
      'engine_off': new ZhiyunWire('1103', { '0002': 0 }), 'trunk_unlock': new ZhiyunWire('1106', { '0002': 1 }), 'window_open': new ZhiyunWire('1107', { '3011': 3 }), 'window_vent': new ZhiyunWire('1107', { '3011': 1 }), 'window_close': new ZhiyunWire('1107', { '3011': 0 }),
      'electric_tailgate_open': new ZhiyunWire('1108', { '3023': 1 }), 'electric_tailgate_close': new ZhiyunWire('1108', { '3023': 0 })
    };
    if (simple[this.action]) { return simple[this.action]; }
    if (['engine_on', 'air_on', 'air_temp'].includes(this.action)) {
      if (![5, 10, 15].includes(this.minutes)) { throw new ZhiyunError('invalid_input'); }
      if (this.action === 'engine_on') { return new ZhiyunWire('1103', { '0002': 1, '300D': this.minutes }); }
    }
    if (['air_on', 'air_temp', 'air_off'].includes(this.action)) {
      if (this.airType !== 1) { throw new ZhiyunError('unsupported_air_type'); }
      if (this.action === 'air_off') { return new ZhiyunWire('1105', { '0002': 0, '3010': 1, '3001': 0 }); }
      if (!Number.isInteger(this.temperature) || this.temperature < 16 || this.temperature > 32) { throw new ZhiyunError('invalid_input'); }
      return new ZhiyunWire('1105', { '0002': 1, '3010': 1, '3001': this.temperature * 10, '300D': this.minutes });
    }
    let roofs: Record<string, number> = { 'sunroof_open': 1, 'sunroof_vent': 2, 'sunroof_close': 0 };
    if (['sunroof_open', 'sunroof_vent', 'sunroof_close'].includes(this.action)) {
      let p: JsonObject = { '3017': roofs[this.action], '3025': 11 };
      if (this.sunroofType !== undefined) { if (![0, 1].includes(this.sunroofType)) { throw new ZhiyunError('invalid_input'); } p['3026'] = this.sunroofType; }
      return new ZhiyunWire('1109', p);
    }
    throw new ZhiyunError('unsupported_command');
  }
}
export class ZhiyunClient {
  private session: ZhiyunSession; private transport: HTTPTransport;
  private active: boolean = false; private blocked: boolean = false; private ticket?: ZhiyunTicket;
  constructor(session: ZhiyunSession = new ZhiyunSession(), transport: HTTPTransport = new NativeHTTPTransport()) { this.session = ZhiyunSession.fromJson(session.toJson()); this.transport = transport; }
  private begin(): void { if (this.active) { throw new ZhiyunError('busy'); } this.active = true; }
  exportSession(): ZhiyunSession { return ZhiyunSession.fromJson(this.session.toJson()); }
  outstandingTicket(): ZhiyunTicket | undefined { return this.ticket ? ZhiyunTicket.fromJson(this.ticket.toJson()) : undefined; }
  restoreTicket(t: ZhiyunTicket): void { this.begin(); try { if (this.blocked) { throw new ZhiyunError('unresolved'); } if (!t.vin || !t.sequence) { throw new ZhiyunError('invalid_input'); } this.ticket = ZhiyunTicket.fromJson(t.toJson()); this.blocked = true; } finally { this.active = false; } }
  acknowledgeVehicleChecked(): void { this.begin(); try { this.blocked = false; this.ticket = undefined; } finally { this.active = false; } }
  private async call(service: string, data: JsonObject, auth: boolean = false): Promise<JsonObject> {
    if (!auth && !this.session.globalId) { throw new ZhiyunError('authentication'); }
    let body: JsonObject = { 'requestId': util.generateRandomUUID(true).replace(/-/g, ''), 'version': '0300', 'businessId': '100', 'globalId': auth ? '' : this.session.globalId, 'serviceType': service, 'data': data };
    let r = await this.transport.request('POST', 'https://cloudrivechery.mychery.com/cheryT15/app/command.do', { 'Content-Type': 'application/json', 'Accept': 'application/json', 'User-Agent': 'Android Device' }, JSON.stringify(body), 65000);
    if (r.status !== 200) { throw new ZhiyunError('http', r.status.toString()); }
    let value = object(JSON.parse(r.body) as Object);
    if (typeof value['resultCode'] !== 'string' || !str(value['resultCode'])) { throw new ZhiyunError('protocol'); }
    if (str(value['resultCode']) !== '0200') { if (str(value['resultCode']) === '0406') { this.session.globalId = ''; } throw new ZhiyunError('service', str(value['resultCode']), str(value['resultMsg'])); }
    return value;
  }
  private phone(v: string): void { if (!/^[0-9]{11}$/.test(v)) { throw new ZhiyunError('invalid_input'); } }
  private code(v: string): void { if (!/^[0-9]{4,8}$/.test(v)) { throw new ZhiyunError('invalid_input'); } }
  async sendLoginCode(phone: string): Promise<void> { this.begin(); try { this.phone(phone); await this.call('920', { 'appName': '0', 'telephone': phone, 'type': '7' }, true); } finally { this.active = false; } }
  async sendDeviceCode(phone: string): Promise<void> { this.begin(); try { this.phone(phone); await this.call('107', { 'appName': '0', 'loginName': phone, 'loginMethod': '2' }, true); } finally { this.active = false; } }
  async verifyDevice(phone: string, code: string): Promise<void> { this.begin(); try { this.phone(phone); this.code(code); await this.call('108', { 'appName': '0', 'loginName': phone, 'loginMethod': '2', 'deviceId': this.session.deviceId, 'validateCode': code }, true); } finally { this.active = false; } }
  async login(phone: string, code: string): Promise<void> {
    this.begin(); try { this.phone(phone); this.code(code); this.session.globalId = '';
      await this.call('921', { 'telephone': phone, 'type': '7', 'validateCode': code }, true);
      let v = await this.call('105', { 'telephone': phone, 'validateCode': code, 'appName': '0', 'appType': '0', 'deviceId': this.session.deviceId, 'token': this.session.deviceId }, true);
      if (typeof v['globalId'] !== 'string' || !str(v['globalId'])) { throw new ZhiyunError('protocol'); } this.session.globalId = str(v['globalId']);
    } finally { this.active = false; }
  }
  private async cars(): Promise<JsonObject[]> {
    let v = await this.call('900', {}); let d = object(v['data']);
    if (!Array.isArray(d['vehicleList'])) { throw new ZhiyunError('protocol'); } return d['vehicleList'] as JsonObject[];
  }
  async vehicles(): Promise<JsonObject[]> { this.begin(); try { return await this.cars(); } finally { this.active = false; } }
  /** Reads the original service973 date tree after a fresh, unique current-account binding check. */
  async tripRecords(vin: string, searchDateId: string = ''): Promise<JsonObject> {
    this.begin(); try {
      if (typeof vin !== 'string' || !/^[A-HJ-NPR-Z0-9]{17}$/.test(vin) || typeof searchDateId !== 'string' ||
        (searchDateId !== '' && !/^[\x21-\x7e]{1,128}$/.test(searchDateId))) { throw new ZhiyunError('invalid_input'); }
      const cars = await this.cars(); let matches = 0;
      cars.forEach((car: JsonObject) => {
        if (car === null || typeof car !== 'object' || Array.isArray(car)) { throw new ZhiyunError('protocol'); }
        if (car['vin'] === vin) { matches++; }
      });
      if (matches !== 1) { throw new ZhiyunError('invalid_input'); }
      const raw = (await this.call('973', { 'vin': vin, 'searchDateId': searchDateId }))['data'];
      if (raw === null || typeof raw !== 'object' || Array.isArray(raw)) { throw new ZhiyunError('protocol'); }
      const data = raw as JsonObject;
      if (!Array.isArray(data['dateList'])) { throw new ZhiyunError('protocol'); }
      (data['dateList'] as Object[]).forEach((item: Object) => {
        if (item === null || typeof item !== 'object' || Array.isArray(item)) { throw new ZhiyunError('protocol'); }
        const day = item as JsonObject; const list = day['list'];
        if (list === undefined || list === null) { return; }
        if (!Array.isArray(list)) { throw new ZhiyunError('protocol'); }
        (list as Object[]).forEach((trip: Object) => {
          if (trip === null || typeof trip !== 'object' || Array.isArray(trip)) { throw new ZhiyunError('protocol'); }
        });
      });
      return data;
    } catch (error) {
      if (error instanceof ZhiyunError) { throw error; }
      if (error instanceof SyntaxError || (error instanceof CheryError && error.kind === 'protocol')) { throw new ZhiyunError('protocol'); }
      if (error instanceof Error) { throw error; }
      throw new ZhiyunError('protocol');
    } finally { this.active = false; }
  }
  async vehicleState(vin: string): Promise<JsonObject> { this.begin(); try { if (!vin) { throw new ZhiyunError('invalid_input'); } return object((await this.call('911', { 'vin': vin }))['data']); } finally { this.active = false; } }
  async permissions(vin: string): Promise<JsonObject> {
    this.begin(); try {
      if (!vin.trim()) { throw new ZhiyunError('invalid_input'); }
      let matches = (await this.cars()).filter((car: JsonObject) => str(car['vin']) === vin);
      if (matches.length !== 1) { throw new ZhiyunError('invalid_input'); }
      let data: JsonObject = { 'vin': vin };
      let flag = VehicleCapabilities.code(matches[0]['isBluetoothAuth']);
      if (flag === '0' || flag === '1') { data['isBluetoothAuth'] = flag; }
      let response = await this.call('972', data);
      if (!response['data'] || typeof response['data'] !== 'object' || Array.isArray(response['data'])) { throw new ZhiyunError('protocol'); }
      return object(response['data']);
    } finally { this.active = false; }
  }
  async submit(command: ZhiyunCommand, vin: string, credential: string, pin: string = ''): Promise<ZhiyunTicket> {
    this.begin(); try {
      if (this.blocked) { throw new ZhiyunError('unresolved'); }
      let wire = command.wire(); let data: JsonObject = { 'vin': vin, 'instruction': wire.instruction, 'paras': wire.parameters };
      if (credential === 'native_passwordless') { data['passwordType'] = '2'; }
      else if (credential === 'numeric_pin' && /^[0-9]+$/.test(pin)) {
        let md = cryptoFramework.createMd('SHA256'); await md.update({ data: ProtocolCrypto.bytes(pin) });
        let hex = Array.from((await md.digest()).data).map((n: number) => n.toString(16).padStart(2, '0')).join('');
        data['passwordType'] = '0'; data['safePasswd'] = ProtocolCrypto.base64(ProtocolCrypto.bytes(hex));
      } else { throw new ZhiyunError('invalid_input'); }
      let cars = await this.cars(); if (!vin || !cars.some((c: JsonObject) => str(c['vin']) === vin)) { throw new ZhiyunError('invalid_input'); }
      this.blocked = true;
      let v: JsonObject;
      try { v = await this.call('970', data); } catch (e) { let error = e as ZhiyunError; if (error.kind === 'service') { this.blocked = false; throw error; } throw new ZhiyunError('uncertain'); }
      if (!v['data'] || typeof v['data'] !== 'object' || Array.isArray(v['data'])) { throw new ZhiyunError('uncertain'); }
      let d = object(v['data']); if (str(d['result']) !== '1' || typeof d['seq'] !== 'string' || !str(d['seq'])) { throw new ZhiyunError('uncertain'); }
      let t = new ZhiyunTicket(vin, str(d['seq']), wire.instruction); this.ticket = ZhiyunTicket.fromJson(t.toJson()); return t;
    } finally { this.active = false; }
  }
  async receipt(t: ZhiyunTicket): Promise<ZhiyunReceipt> {
    this.begin(); try {
      let d = object((await this.call('911', { 'vin': t.vin }))['data']); let match = str(d['vin']) === t.vin && str(d['seq']) === t.sequence;
      let result = match ? str(d['result']) : ''; let status = result === '0' ? 'succeeded' : result === '1' ? 'failed' : 'pending';
      if (result === '5' || (result === '4' && t.instruction === '1109' && str(d['hasAsy']) === '0')) { status = 'requires_vehicle_confirmation'; }
      if (this.ticket && this.ticket.toJson() === t.toJson() && ['succeeded', 'failed'].includes(status)) { this.blocked = false; this.ticket = undefined; }
      return new ZhiyunReceipt(status, result, match ? str(d['msg']) : '', d);
    } finally { this.active = false; }
  }
  async normalizedVehicleState(vin: string): Promise<JsonObject> { let raw = await this.vehicleState(vin); if (str(raw['vin']) !== vin) { throw new ZhiyunError('protocol'); } return ZhiyunResponses.state(raw); }
  async waitForReceipt(t: ZhiyunTicket, deadline: number = 65000, interval: number = 5000): Promise<ZhiyunReceipt> {
    if (!Number.isFinite(deadline) || !Number.isFinite(interval) || deadline <= 0 || interval < 1000) { throw new ZhiyunError('invalid_input'); }
    let end = systemDateTime.getUptime(systemDateTime.TimeType.STARTUP, false) + deadline;
    while (true) { let r = await this.receipt(t); if (r.status !== 'pending') { return r; } let remaining = end - systemDateTime.getUptime(systemDateTime.TimeType.STARTUP, false); if (remaining <= 0) { throw new ZhiyunError('deadline'); } await new Promise<void>((resolve: () => void) => { setTimeout(resolve, Math.min(interval, remaining)); }); }
  }
}
