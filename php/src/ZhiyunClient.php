<?php
declare(strict_types=1);
namespace CheryVehicleSDK;

final class ZhiyunException extends \RuntimeException {
    public function __construct(public readonly string $kind, public readonly string $businessCode='', public readonly string $serverMessage='') { parent::__construct('Zhiyun '.$kind.($businessCode!==''?' ('.$businessCode.')':'')); }
}
final class ZhiyunTicket {
    public function __construct(public readonly string $vin, public readonly string $sequence, public readonly string $instruction) {}
    public function toArray(): array {return ['vin'=>$this->vin,'sequence'=>$this->sequence,'instruction'=>$this->instruction];}
    public function __debugInfo(): array {return ['ticket'=>'[redacted]'];}
}
/** Separate 0300 session; never pass a Chery App or NTSP token. Persist an in-flight marker before submit. */
final class ZhiyunClient {
    private const URL='https://cloudrivechery.mychery.com/cheryT15/app/command.do';
    private array $session;
    private Transport $http;
    private bool $blocked=false;
    private ?ZhiyunTicket $ticket=null;
    public function __construct(?array $session=null, ?Transport $transport=null) {
        $this->session=$session??['protocol'=>'zhiyun0300','version'=>1,'device_id'=>bin2hex(random_bytes(16)),'global_id'=>''];
        if (($this->session['protocol']??'')!=='zhiyun0300' || ($this->session['version']??null)!==1 || !is_string($this->session['device_id']??null) || $this->session['device_id']==='' || !is_string($this->session['global_id']??null)) {throw new ZhiyunException('invalid_session');}
        $this->http=$transport??new CurlTransport();
    }
    public function __debugInfo(): array {return ['client'=>'[redacted]'];}
    public function exportSession(): array {return $this->session;}
    public function outstandingTicket(): ?ZhiyunTicket {return $this->ticket;}
    public function restoreTicket(ZhiyunTicket $t): void {if($this->blocked){throw new ZhiyunException('unresolved');}if($t->vin===''||$t->sequence===''){throw new ZhiyunException('invalid_input');}$this->ticket=$t;$this->blocked=true;}
    public function acknowledgeVehicleChecked(): void {$this->blocked=false;$this->ticket=null;}
    private static function phone(string $v):void{if(!preg_match('/^[0-9]{11}$/D',$v)){throw new ZhiyunException('invalid_input');}}
    private static function code(string $v):void{if(!preg_match('/^[0-9]{4,8}$/D',$v)){throw new ZhiyunException('invalid_input');}}
    private function call(string $service,array $data,bool $auth=false,bool $requireObjectData=false,?callable $dataValidator=null):array {
        if(!$auth && $this->session['global_id']===''){throw new ZhiyunException('authentication');}
        $body=json_encode(['requestId'=>bin2hex(random_bytes(16)),'version'=>'0300','businessId'=>'100','globalId'=>$auth?'':$this->session['global_id'],'serviceType'=>$service,'data'=>(object)$data],JSON_THROW_ON_ERROR|JSON_UNESCAPED_UNICODE);
        $r=$this->http->request('POST',self::URL,['Content-Type'=>'application/json','Accept'=>'application/json','User-Agent'=>'Android Device'],$body,65);
        if(($r['status']??0)!==200){throw new ZhiyunException('http',(string)($r['status']??0));}
        try{$v=json_decode($r['body'],true,512,JSON_THROW_ON_ERROR);}catch(\JsonException){throw new ZhiyunException('protocol');}
        if(!is_array($v)||!is_string($v['resultCode']??null)||$v['resultCode']===''){throw new ZhiyunException('protocol');}
        if($v['resultCode']!=='0200'){if($v['resultCode']==='0406'){$this->session['global_id']='';}throw new ZhiyunException('service',$v['resultCode'],(string)($v['resultMsg']??''));}
        if($requireObjectData){$decoded=json_decode($r['body']);if(!$decoded instanceof \stdClass||!($decoded->data??null) instanceof \stdClass){throw new ZhiyunException('protocol');}if($dataValidator!==null){$dataValidator($decoded->data);}}return $v;
    }
    public function sendLoginCode(string $phone):void{self::phone($phone);$this->call('920',['appName'=>'0','telephone'=>$phone,'type'=>'7'],true);}
    public function sendDeviceCode(string $phone):void{self::phone($phone);$this->call('107',['appName'=>'0','loginName'=>$phone,'loginMethod'=>'2'],true);}
    public function verifyDevice(string $phone,string $code):void{self::phone($phone);self::code($code);$this->call('108',['appName'=>'0','deviceId'=>$this->session['device_id'],'loginName'=>$phone,'loginMethod'=>'2','validateCode'=>$code],true);}
    public function login(string $phone,string $code):void{
        self::phone($phone);self::code($code);$this->session['global_id']='';
        $this->call('921',['telephone'=>$phone,'type'=>'7','validateCode'=>$code],true);
        $v=$this->call('105',['telephone'=>$phone,'validateCode'=>$code,'appName'=>'0','appType'=>'0','deviceId'=>$this->session['device_id'],'token'=>$this->session['device_id']],true);
        if(!is_string($v['globalId']??null)||$v['globalId']===''){throw new ZhiyunException('protocol');}$this->session['global_id']=$v['globalId'];
    }
    public function vehicles():array{$v=$this->call('900',[]);if(!is_array($v['data']['vehicleList']??null)||!array_is_list($v['data']['vehicleList'])){throw new ZhiyunException('protocol');}return $v['data']['vehicleList'];}
    /** Reads the raw trip tree; searchDateId is an opaque OEM cursor, including empty. */
    public function tripRecords(string $vin,mixed $searchDateId=''):array {
        if(!preg_match('/^[A-HJ-NPR-Z0-9]{17}$/D',$vin)||!is_string($searchDateId)||strlen($searchDateId)>128||($searchDateId!==''&&preg_match('/^[\x21-\x7e]+$/D',$searchDateId)!==1)){throw new ZhiyunException('invalid_input');}
        $matches=0;foreach($this->vehicles() as $car){if(is_array($car)&&($car['vin']??null)===$vin){$matches++;}}
        if($matches!==1){throw new ZhiyunException('invalid_input');}
        $value=$this->call('973',['vin'=>$vin,'searchDateId'=>$searchDateId],false,true,static function(\stdClass $data):void{
            if(!is_array($data->dateList??null)){throw new ZhiyunException('protocol');}
            foreach($data->dateList as $day){
                if(!$day instanceof \stdClass){throw new ZhiyunException('protocol');}
                if(($day->list??null)!==null){
                    if(!is_array($day->list)){throw new ZhiyunException('protocol');}
                    foreach($day->list as $trip){if(!$trip instanceof \stdClass){throw new ZhiyunException('protocol');}}
                }
            }
        });return $value['data'];
    }
    public function permissions(string $vin):array {
        if(trim($vin)===''){throw new ZhiyunException('invalid_input');}
        $matches=[];foreach($this->vehicles() as $car){if(is_array($car)&&($car['vin']??null)===$vin){$matches[]=$car;}}
        if(count($matches)!==1){throw new ZhiyunException('invalid_input');}
        $data=['vin'=>$vin];$flag=VehicleCapabilities::code($matches[0]['isBluetoothAuth']??null);if(in_array($flag,['0','1'],true)){$data['isBluetoothAuth']=$flag;}
        $value=$this->call('972',$data,false,true);return $value['data'];
    }
    public function vehicleState(string $vin):array{if($vin===''){throw new ZhiyunException('invalid_input');}$v=$this->call('911',['vin'=>$vin]);if(!is_array($v['data']??null)){throw new ZhiyunException('protocol');}return $v['data'];}
    public static function prepareCommand(string $action,array $p=[]):array {
        $simple=['find_car'=>['1101',[]],'lock'=>['1104',['0002'=>0]],'unlock'=>['1104',['0002'=>1]],'engine_off'=>['1103',['0002'=>0]],'trunk_unlock'=>['1106',['0002'=>1]],'window_open'=>['1107',['3011'=>3]],'window_vent'=>['1107',['3011'=>1]],'window_close'=>['1107',['3011'=>0]],'electric_tailgate_open'=>['1108',['3023'=>1]],'electric_tailgate_close'=>['1108',['3023'=>0]]];
        if(isset($simple[$action])){return $simple[$action];}
        $minutes=$p['minutes']??5;$temperature=$p['temperature']??24;$air=$p['air_type']??1;
        if(in_array($action,['engine_on','air_on','air_temp'],true)){
            if(!in_array($minutes,[5,10,15],true)){throw new ZhiyunException('invalid_input');}
            if($action==='engine_on'){return ['1103',['0002'=>1,'300D'=>$minutes]];}
        }
        if(in_array($action,['air_on','air_temp','air_off'],true)){
            if($air!==1){throw new ZhiyunException('unsupported_air_type');}
            if($action==='air_off'){return ['1105',['0002'=>0,'3010'=>1,'3001'=>0]];}
            if(!is_int($temperature)||$temperature<16||$temperature>32){throw new ZhiyunException('invalid_input');}
            return ['1105',['0002'=>1,'3010'=>1,'3001'=>$temperature*10,'300D'=>$minutes]];
        }
        $roof=['sunroof_open'=>1,'sunroof_vent'=>2,'sunroof_close'=>0];
        if(isset($roof[$action])){$data=['3017'=>$roof[$action],'3025'=>11];if(isset($p['sunroof_type'])){if(!in_array($p['sunroof_type'],[0,1],true)){throw new ZhiyunException('invalid_input');}$data['3026']=$p['sunroof_type'];}return ['1109',$data];}
        throw new ZhiyunException('unsupported_command');
    }
    public function submit(string $action,string $vin,string $credential,array $parameters=[],?string $pin=null):ZhiyunTicket{
        if($this->blocked){throw new ZhiyunException('unresolved');}[$code,$paras]=self::prepareCommand($action,$parameters);
        $data=['vin'=>$vin,'instruction'=>$code,'paras'=>(object)$paras];
        if($credential==='native_passwordless'){$data['passwordType']='2';}
        elseif($credential==='numeric_pin' && $pin!==null && preg_match('/^[0-9]+$/D',$pin)){$data['passwordType']='0';$data['safePasswd']=base64_encode(hash('sha256',$pin));}
        else{throw new ZhiyunException('invalid_input');}
        $found=false;foreach($this->vehicles() as $car){if($vin!==''&&($car['vin']??null)===$vin){$found=true;}}if(!$found){throw new ZhiyunException('invalid_input');}
        $this->blocked=true;
        try{$v=$this->call('970',$data);}catch(ZhiyunException $e){if($e->kind==='service'){$this->blocked=false;throw $e;}throw new ZhiyunException('uncertain');}catch(\Throwable){throw new ZhiyunException('uncertain');}
        $d=$v['data']??[];if((string)($d['result']??'')!=='1'||!is_string($d['seq']??null)||$d['seq']===''){throw new ZhiyunException('uncertain');}
        $this->ticket=new ZhiyunTicket($vin,$d['seq'],$code);return $this->ticket;
    }
    public function receipt(ZhiyunTicket $ticket):array{
        $d=$this->vehicleState($ticket->vin);$match=($d['vin']??null)===$ticket->vin&&($d['seq']??null)===$ticket->sequence;$r=$match?(string)($d['result']??''):'';$status=match($r){'0'=>'succeeded','1'=>'failed',default=>'pending'};
        if($r==='5'||($r==='4'&&$ticket->instruction==='1109'&&(string)($d['hasAsy']??'')==='0')){$status='requires_vehicle_confirmation';}
        if($this->ticket!==null && $this->ticket->toArray()===$ticket->toArray() && in_array($status,['succeeded','failed'],true)){$this->ticket=null;$this->blocked=false;}
        return ['status'=>$status,'result'=>$r,'message'=>$match?(string)($d['msg']??''):'','state'=>$d];
    }
    public function normalizedVehicleState(string $vin):array {$raw=$this->vehicleState($vin);if(($raw['vin']??null)!==$vin){throw new ZhiyunException('protocol');}return ZhiyunResponses::state($raw);}
    public function normalizedReceipt(ZhiyunTicket $ticket):array {return ZhiyunResponses::receipt($this->receipt($ticket));}
    public function waitForReceipt(ZhiyunTicket $ticket,float $deadline=65,float $interval=5):array{
        if(!is_finite($deadline)||!is_finite($interval)||$deadline<=0||$interval<1){throw new ZhiyunException('invalid_input');}$end=hrtime(true)/1e9+$deadline;
        do{$r=$this->receipt($ticket);if($r['status']!=='pending'){return $r;}$left=$end-hrtime(true)/1e9;if($left<=0){throw new ZhiyunException('deadline');}usleep((int)(min($interval,$left)*1e6));}while(true);
    }
}
