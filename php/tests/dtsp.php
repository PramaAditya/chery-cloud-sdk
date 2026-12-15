<?php
declare(strict_types=1);
require_once __DIR__.'/../autoload.php';
use CheryVehicleSDK\{DTSP,Client,Transport,TransportException,CommandUncertainException,CommandTicket,SdkException};
function dtspCheck(bool $ok,string $label):void{if(!$ok){throw new RuntimeException($label);}}
const DTSP_VIN='LAAAAAAAAAAAAAAAA';
$env=DTSP::envelope(['vin'=>DTSP_VIN],'0123456789abcdef0123456789abcdef','test-app','test-secret');dtspCheck($env['sign']==='1JYOJA6XPLMN8JN7NZKYJHSYPJRYMF1DFZE7GQG+1BQ=','DTSP envelope golden');
foreach(['0'=>'0','1'=>'3','2'=>'1'] as $a=>$b){[, $p]=DTSP::control('window',['controlType'=>(string)$a]);dtspCheck($p['windowState']===$b,'window mapping');}
[, $p]=DTSP::control('air',['airType'=>'1','times'=>'15','frontDefrosting'=>'1']);dtspCheck($p['airType']===1&&$p['airTime']==='15'&&$p['fWinHeatingState']==='1','air wire types');
foreach([['window',['lfType'=>1]],['air',['uvDisinfection'=>'1']],['find_car',['controlType'=>1]],['warm_power',['controlType'=>'1']]] as [$a,$p]){try{DTSP::control($a,$p);throw new RuntimeException('unsupported accepted');}catch(SdkException){}}
final class DTSPTestTransport implements Transport {
 public array $vehicle=[];
 public array $airBody=[];
 public int $calls=0;public bool $fail=false;
 public function request(string $method,string $url,array $headers,?string $body,float $timeout):array{
  if(str_contains($url,'car-manage/list')){return ['status'=>200,'body'=>json_encode(['status'=>200,'data'=>[['vin'=>DTSP_VIN,'platform'=>1,'autMethod'=>'1,2','vehicleTypeId'=>'test']+$this->vehicle]])];}$this->calls++;
  dtspCheck(str_starts_with($url,DTSP::BASE.'/')&&($headers['userId']??'')==='dtsp-user'&&($headers['access_token']??'')==='sdk-token'&&!isset($headers['Authorization'])&&!isset($headers['x-Rc-Pwd'])&&strlen($headers['nonce']??'')===32&&isset($headers['timestamp']),'DTSP header scope');
  $env=json_decode($body,true,512,JSON_THROW_ON_ERROR);$data=json_decode($env['data'],true,512,JSON_THROW_ON_ERROR);
  dtspCheck(DTSP::envelope($data,$env['requestId'])['sign']===$env['sign'],'wire signature');
  $path=parse_url($url,PHP_URL_PATH);$out=[];
  switch($path){
   case '/cheryAppData/vehicleTripRecord/switchData':dtspCheck($data===['vin'=>DTSP_VIN,'userId'=>'dtsp-user'],'trip state body');$out=['switchState'=>1];break;
   case '/cheryAppData/vehicleTripRecord/lastTime':
   case '/cheryAppData/vehicleTripRecord/lastTimeDetailed':dtspCheck($data===['vin'=>DTSP_VIN],'trip read body');$out=['points'=>[]];break;
   case '/cheryAppData/vehicleRealtimeData/getVehicleConditionData':$out=['vin'=>DTSP_VIN,'doorLock'=>'0'];$out=json_encode($out);break;
   case '/cheryAppData/baseData/vehicle/permissionList':dtspCheck(($data['appRoleTypeList']??null)===[1,2],'permission fields');$out=(object)[];break;
   case '/cheryAppControl/vehicleRemoteControl/vehicleCommand/airState':
    $this->airBody=$data;
    $out=['seq'=>'air-seq'];
    break;
   case '/cheryAppControl/vehicleRemoteControl/vehicleCommand/doorState':dtspCheck(count($data)===3&&($data['doorState']??'')==='0'&&$data['userId']==='dtsp-user','common submit fields');if($this->fail){throw new TransportException('lost');}$out=['seq'=>'server-seq'];break;
   case '/cheryAppControl/remoteResult/find':dtspCheck(count($data)===2&&$data['seq']==='server-seq','receipt fields');$out=['vin'=>DTSP_VIN,'seq'=>'server-seq','result'=>0,'num'=>1];break;
   default:throw new RuntimeException('Wrong DTSP route');
  }
  return ['status'=>200,'body'=>json_encode(['resultCode'=>'200','data'=>$out])];
 }
}
$http=new DTSPTestTransport();$c=new Client(transport:$http);$c->importSession(['version'=>1,'app'=>['accessToken'=>'app'],'sdk'=>['sdk_token'=>'sdk-token','userId'=>'ntsp-user','dtspUserId'=>'dtsp-user']]);$c->setControlCredential('opaque');dtspCheck($c->state()->values['doorLock']==='0','state');$c->permissions();$t=$c->lock();dtspCheck($t->seq==='server-seq'&&$t->platform===1&&$t->accepted,'server ticket');dtspCheck($c->commandResult($t)->succeeded(),'receipt');
$c->tripRecordState();dtspCheck($c->lastTrip()===['points'=>[]],'last trip');dtspCheck($c->lastTripDetail()===['points'=>[]],'last trip detail');
$airCases=json_decode(file_get_contents(__DIR__.'/control_vectors.json'),true,512,JSON_THROW_ON_ERROR)['dtsp_air_cases'];
dtspCheck(count($airCases)>0,'DTSP air vectors');
foreach($airCases as $i=>$case){
 $http->vehicle=$case['vehicle'];
 $before=$http->calls;
 $ticket=$c->submitUnverified('air',$case['params'],DTSP_VIN,true);
 $expected=['vin'=>DTSP_VIN,'userId'=>'dtsp-user']+$case['expected'];
 ksort($expected);
 ksort($http->airBody);
 dtspCheck($ticket->seq==='air-seq'&&$http->calls===$before+1&&$expected===$http->airBody,"DTSP climate case $i");
}
$http->vehicle=[];
$n=$http->calls;try{$c->queryNtsp('/asd/v1/rt/data');throw new RuntimeException('NTSP leakage');}catch(SdkException){dtspCheck($n===$http->calls,'NTSP leakage request');}
$http->fail=true;try{$c->lock();throw new RuntimeException('lost accepted');}catch(CommandUncertainException $e){dtspCheck($e->ticket->seq===''&&$e->ticket->platform===1&&$http->calls===$n+1,'uncertain no retry');try{$c->commandResult($e->ticket);throw new RuntimeException('empty seq polled');}catch(SdkException){dtspCheck($http->calls===$n+1,'empty seq request');}}
$t=new CommandTicket(DTSP_VIN,'s','lock',true,1);$b=['vin'=>DTSP_VIN,'seq'=>'s','result'=>0,'num'=>1];dtspCheck(DTSP::result($b,$t)->succeeded(),'final');$b['asyncLater']=1;dtspCheck(DTSP::result($b,$t)->status==='intermediate','async');unset($b['asyncLater']);$b['num']=0;dtspCheck(DTSP::result($b,$t)->status==='intermediate','num0');$b['vin']='other';dtspCheck(DTSP::result($b,$t)->status==='pending','VIN mismatch');$b['vin']=DTSP_VIN;$b['seq']='other';dtspCheck(DTSP::result($b,$t)->status==='pending','seq mismatch');
echo "PASS: DTSP envelope, mappings, state, controls, receipt and no retry checks\n";

$messageTicket=new \CheryVehicleSDK\CommandTicket(VIN,'message-seq','engine_start',true,1);
foreach([['车内有钥匙，无法远控','车内有钥匙，无法远控'],[null,''],[12,'']] as [$value,$expected]) {
 $body=['vin'=>VIN,'seq'=>$messageTicket->seq,'result'=>1,'codeMsg'=>$value,'codeList'=>[['code'=>'12']]];
 $result=\CheryVehicleSDK\DTSP::result($body,$messageTicket);
 check($result->message===$expected && $result->status==='failed' && $result->reasons===[['code'=>'12']],'DTSP service message preserved');
 check($result->jsonSerialize()['message']===$expected,'DTSP serialized message');
 $body['vin']='other';check(\CheryVehicleSDK\DTSP::result($body,$messageTicket)->message==='','DTSP mismatch message hidden');
}
