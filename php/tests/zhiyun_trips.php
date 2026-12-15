<?php
declare(strict_types=1);
if(!function_exists('check')){require_once __DIR__.'/run.php';}
use CheryVehicleSDK\{Transport,TransportException,ZhiyunClient,ZhiyunException};
$tripBaseline=$count;
$tripVectors=json_decode(file_get_contents(__DIR__.'/trip_vectors.json'),false,512,JSON_THROW_ON_ERROR);
$tripVin=$tripVectors->vin;$zyTrips=$tripVectors->zhiyun;
final class ZhiyunTripTransport implements Transport {
 public array $calls=[];
 public function __construct(private array $replies){}
 public function request(string $method,string $url,array $headers,?string $body,float $timeout):array {
  check($method==='POST'&&$url==='https://cloudrivechery.mychery.com/cheryT15/app/command.do','trip fixed POST endpoint');
  check($headers===['Content-Type'=>'application/json','Accept'=>'application/json','User-Agent'=>'Android Device']&&$timeout===65.0,'trip normal headers/timeout');
  $request=json_decode($body,true,512,JSON_THROW_ON_ERROR);$object=json_decode($body,false,512,JSON_THROW_ON_ERROR);
  check(count($request)===6&&$request['version']==='0300'&&$request['businessId']==='100'&&$request['globalId']==='synthetic-global-trip','trip normal current-session envelope');
  check(preg_match('/^[a-f0-9]{32}$/D',$request['requestId'])===1&&!in_array($request['requestId'],array_column($this->calls,'requestId'),true),'trip fresh nonce');
  check(in_array($request['serviceType'],['900','973'],true),'trip never invokes write/other protocol');
  if($request['serviceType']==='900'){check($object->data instanceof stdClass&&get_object_vars($object->data)===[],'900 body is empty object');}
  $this->calls[]=$request;
  if($this->replies===[]){throw new RuntimeException('Unexpected trip request/retry');}
  $reply=array_shift($this->replies);if($reply instanceof Throwable){throw $reply;}return $reply;
 }
}
function zyTripResponse(mixed $data,string $code='0200'):array{return ['status'=>200,'body'=>json_encode(['resultCode'=>$code,'resultMsg'=>'synthetic trip refusal','data'=>$data],JSON_THROW_ON_ERROR)];}
function zyTripVehicleList(array $rows):array{return zyTripResponse(['vehicleList'=>$rows]);}
function zyTripClient(array $replies):array {
 $http=new ZhiyunTripTransport($replies);$client=new ZhiyunClient(['protocol'=>'zhiyun0300','version'=>1,'device_id'=>'synthetic-trip-device','global_id'=>'synthetic-global-trip'],$http);check($http->calls===[],'trip constructor no network');return [$client,$http];
}
function zyTripReject(callable $call,string $message,string $kind=''):ZhiyunException {
 try{$call();}catch(ZhiyunException $error){check($kind===''||$error->kind===$kind,$message);return $error;}throw new RuntimeException($message);
}
foreach([$zyTrips->default_request,$zyTrips->cursor_request] as $request){
 [$c,$h]=zyTripClient([zyTripVehicleList([$zyTrips->vehicle]),zyTripResponse($zyTrips->data)]);
 $result=$request->searchDateId===''?$c->tripRecords($tripVin):$c->tripRecords($tripVin,$request->searchDateId);
 check($result===json_decode(json_encode($zyTrips->data),true),'trip raw tree preserved');
 check(count($h->calls)===2&&array_column($h->calls,'serviceType')===['900','973']&&$h->calls[1]['data']===(array)$request,'900 then exact 973 request');
 check($c->exportSession()['global_id']===$zyTrips->global_id,'trip read preserves current session');
}
foreach(['0','1',null,false] as $flag){
 [$c,$h]=zyTripClient([zyTripVehicleList([['vin'=>$tripVin,'dateList'=>[],'is_tracks_open'=>$flag,'tripSwitchStatus'=>'0']]),zyTripResponse($zyTrips->valid_empty_data)]);
 check($c->tripRecords($tripVin)===['dateList'=>[]]&&count($h->calls)===2,'empty dateList/record flags do not gate 973');
}
[$c,$h]=zyTripClient([]);
foreach(['',strtolower($tripVin),' '.$tripVin,$tripVin.' ','LVVTEST000000000I','LVVTEST000000000O','LVVTEST000000000Q',str_repeat('车',17)] as $badVin){zyTripReject(fn()=>$c->tripRecords($badVin),'invalid trip VIN','invalid_input');}
foreach([null,true,1,[],'has space',"\n","\x7f",'游标',str_repeat('a',129)] as $cursor){zyTripReject(fn()=>$c->tripRecords($tripVin,$cursor),'invalid trip cursor','invalid_input');}
check($h->calls===[],'invalid trip inputs fail before HTTP');
foreach([[],[['vin'=>'LVVTEST0000000002']],[$zyTrips->vehicle,$zyTrips->vehicle]] as $rows){[$c,$h]=zyTripClient([zyTripVehicleList($rows)]);zyTripReject(fn()=>$c->tripRecords($tripVin),'trip requires unique current-account VIN','invalid_input');check(count($h->calls)===1&&$h->calls[0]['serviceType']==='900','binding error never sends 973');}
[$c,$h]=zyTripClient([zyTripVehicleList([$zyTrips->vehicle]),zyTripResponse($zyTrips->valid_empty_data)]);check($c->tripRecords($tripVin,str_repeat('!',128))===['dateList'=>[]],'opaque cursor boundary accepted');
$http=new ZhiyunTripTransport([]);$c=new ZhiyunClient(['protocol'=>'zhiyun0300','version'=>1,'device_id'=>'synthetic-trip-device','global_id'=>''],$http);zyTripReject(fn()=>$c->tripRecords($tripVin),'trip requires current session','authentication');check($http->calls===[],'empty session does not log in');

$optional=[(object)['dateList'=>[(object)[]],'unknown'=>null],(object)['dateList'=>[(object)['list'=>[(object)['points'=>null],(object)['points'=>'opaque-points','mileage'=>'3.2','distance'=>'10分钟']]]]]];
foreach([$zyTrips->valid_empty_data,$zyTrips->valid_optional_lists,...$optional] as $data){[$c,$h]=zyTripClient([zyTripVehicleList([$zyTrips->vehicle]),zyTripResponse($data)]);check($c->tripRecords($tripVin)===json_decode(json_encode($data),true)&&count($h->calls)===2,'valid optional lists and raw points preserved');}
$malformed=[...$zyTrips->malformed_data,'invalid',(object)['dateList'=>[[]]],(object)['dateList'=>[(object)['list'=>[[]]]]],(object)['dateList'=>[(object)['list'=>'invalid']]]];
foreach($malformed as $data){[$c,$h]=zyTripClient([zyTripVehicleList([$zyTrips->vehicle]),zyTripResponse($data)]);zyTripReject(fn()=>$c->tripRecords($tripVin),'malformed trip/day/list rejected','protocol');check(count($h->calls)===2,'malformed trip not retried');}

foreach(['900','973'] as $stage){foreach(['0204','0406','0838'] as $code){
 $failure=zyTripResponse($zyTrips->valid_empty_data,$code);$replies=$stage==='900'?[$failure]:[zyTripVehicleList([$zyTrips->vehicle]),$failure];[$c,$h]=zyTripClient($replies);
 $error=zyTripReject(fn()=>$c->tripRecords($tripVin),'trip business failure retained','service');check($error->businessCode===$code&&$error->serverMessage==='synthetic trip refusal'&&!str_contains($error->getMessage(),'refusal')&&count($h->calls)===count($replies),'trip code/message safe and no retry');
 if($code==='0406'){check($c->exportSession()['global_id']==='','0406 clears session');$before=count($h->calls);zyTripReject(fn()=>$c->tripRecords($tripVin),'0406 no automatic login','authentication');check(count($h->calls)===$before,'0406 no extra HTTP');}
}}
foreach(['900','973'] as $stage){foreach([['status'=>503,'body'=>'{}'],['status'=>200,'body'=>'{'],['status'=>200,'body'=>'[]'],['status'=>200,'body'=>'null'],new TransportException('synthetic transport loss')] as $failure){
 $replies=$stage==='900'?[$failure]:[zyTripVehicleList([$zyTrips->vehicle]),$failure];[$c,$h]=zyTripClient($replies);
 try{$c->tripRecords($tripVin);throw new RuntimeException('Trip transport/HTTP/JSON failure accepted');}catch(ZhiyunException|TransportException){check(count($h->calls)===count($replies),'trip transport/HTTP/JSON failure not retried');}
}}
echo 'PASS: '.($count-$tripBaseline)." Zhiyun trip checks\n";
