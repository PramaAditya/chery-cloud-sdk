<?php
declare(strict_types=1);
if(!function_exists('check')){require_once __DIR__.'/run.php';}
use CheryVehicleSDK\{Client,Crypto,DTSP,Transport,SdkException,ProtocolException,BusinessException,TransportException};
$cheryTripBaseline=$count;
$cheryTripVectors=json_decode(file_get_contents(__DIR__.'/trip_vectors.json'),true,512,JSON_THROW_ON_ERROR);
$ctVin=$cheryTripVectors['vin'];$ctVectors=$cheryTripVectors['ntsp'];
final class CheryTripTransport implements Transport {
 public array $rows;public array $paths=[];public array $bodies=[];public int $lists=0;public mixed $payload=null;public bool $stringBody=false;public string $mode='';
 public function __construct(public string $vin,mixed $platform){$this->rows=[['vin'=>$vin,'platform'=>$platform,'tripSwitchStatus'=>'0']];}
 public function request(string $method,string $url,array $headers,?string $body,float $timeout):array{
  if(str_contains($url,'car-manage/list')){$this->lists++;return ['status'=>200,'body'=>json_encode(['status'=>200,'data'=>$this->rows],JSON_THROW_ON_ERROR|JSON_PRESERVE_ZERO_FRACTION)];}
  $path=parse_url($url,PHP_URL_PATH);$this->paths[]=$path;check($method==='POST','trip read OEM POST');$data=json_decode($body,true,512,JSON_THROW_ON_ERROR);
  $dtsp=str_starts_with($path,'/cheryAppData/');
  if($dtsp){$data=json_decode($data['data'],true,512,JSON_THROW_ON_ERROR);check(($headers['userId']??null)==='synthetic-trip-user'&&($headers['access_token']??null)==='fixture-sdk'&&!isset($headers['Authorization']),'DTSP original trip identity');}
  else{
   $config=Client::defaultConfig();check(str_starts_with($path,'/asd/v1/vehicle/drive/record')&&$url===rtrim($config['ntsp_base'],'/').$path,'NTSP trip exact host/routes');
   check(($headers['userId']??null)==='fixture-user'&&($headers['Authorization']??null)==='fixture-sdk'&&!isset($headers['access_token']),'NTSP trip identity isolation');
   check($data===['vin'=>$this->vin],'NTSP trip body only bound VIN');check($headers['sign']===Crypto::sign($data,$config['ntsp_app_secret'],$headers['nonce'],$headers['timestamp'],$config['brand']),'NTSP trip normal signature');
  }
  $this->bodies[]=$data;
  if($this->mode==='business'){return ['status'=>200,'body'=>'{"code":"A00088","message":"synthetic trip refusal"}'];}
  if($this->mode==='http'){return ['status'=>503,'body'=>'{}'];}if($this->mode==='json'){return ['status'=>200,'body'=>'{'];}if($this->mode==='lost'){throw new TransportException('synthetic trip response lost');}
  $payload=$this->payload;if($this->stringBody){$payload=json_encode($payload,JSON_THROW_ON_ERROR);}
  return ['status'=>200,'body'=>json_encode($dtsp?['resultCode'=>'200','data'=>$payload]:['code'=>'000000','body'=>$payload],JSON_THROW_ON_ERROR)];
 }
}
function cheryTripClient(string $vin,mixed $platform,bool $withDtsp=false):array {
 $http=new CheryTripTransport($vin,$platform);$client=new Client(transport:$http);$sdk=['sdk_token'=>'fixture-sdk','userId'=>'fixture-user'];if($withDtsp){$sdk['dtspUserId']='synthetic-trip-user';}
 $client->importSession(['version'=>1,'app'=>['accessToken'=>'fixture-app'],'sdk'=>$sdk]);return [$client,$http];
}
function cheryTripReject(callable $call,string $message):void{try{$call();}catch(SdkException){check(true,$message);return;}throw new RuntimeException($message);}
$ctMethods=['state'=>'tripRecordState','last'=>'lastTrip','detail'=>'lastTripDetail','week'=>'tripRecords'];
foreach([0,'0',0.0] as $platform){foreach([false,true] as $encoded){
 [$c,$h]=cheryTripClient($ctVin,$platform);$h->stringBody=$encoded;
 foreach($ctMethods as $kind=>$method){$h->payload=$ctVectors['data'][$kind];$result=$c->$method($ctVin);check($result===$h->payload,'raw NTSP trip shape unchanged');$last=count($h->paths)-1;check($h->paths[$last]===$ctVectors['routes'][$kind]&&$h->bodies[$last]===$ctVectors['request'],'shared NTSP trip route/body');}
 check($h->lists===4&&count($h->paths)===4,'fresh bound list for each NTSP read');
}}
[$c,$h]=cheryTripClient($ctVin,0);
foreach([false,true] as $encoded){$h->stringBody=$encoded;foreach([null,[],['points'=>null,'unknown'=>'preserve']] as $payload){$h->payload=$payload;check($c->tripRecords()===$payload,'NTSP raw null/array/object output');}}
foreach([2,'2',null,true,false,'unknown','0.0',0.5,[],(object)[]] as $platform){[$c,$h]=cheryTripClient($ctVin,$platform);foreach($ctMethods as $method){cheryTripReject(fn()=>$c->$method($ctVin),'unsupported trip platform');}check($h->paths===[],'unsupported trip platform sends no protocol request');}
foreach(['foreign','duplicate'] as $mode){[$c,$h]=cheryTripClient($ctVin,0);$h->rows=$mode==='foreign'?[['vin'=>'LVVTEST0000000002','platform'=>0]]:[$h->rows[0],$h->rows[0]];foreach($ctMethods as $method){cheryTripReject(fn()=>$c->$method($ctVin),'trip VIN not uniquely bound');}check($h->paths===[],'foreign/ambiguous VIN sends no trip');}
[$c,$h]=cheryTripClient($ctVin,0);$h->payload=$ctVectors['data']['week'];$c->tripRecords($ctVin);$h->rows=[];cheryTripReject(fn()=>$c->tripRecords($ctVin),'trip does not cache binding');check(count($h->paths)===1,'fresh binding required');
foreach(['business','http','json','lost'] as $mode){[$c,$h]=cheryTripClient($ctVin,0);$h->mode=$mode;foreach($ctMethods as $method){$before=count($h->paths);try{$c->$method($ctVin);throw new RuntimeException('trip failure accepted');}catch(SdkException $error){check(count($h->paths)===$before+1,'NTSP trip failure never retried/fallback');if($mode==='business'){check($error instanceof BusinessException&&$error->businessCode==='A00088'&&$error->serverMessage==='synthetic trip refusal','NTSP trip business failure preserved');}}}}
foreach([1,'1',1.0] as $platform){
 [$c,$h]=cheryTripClient($ctVin,$platform,true);$h->payload=['points'=>[]];
 foreach(['tripRecordState'=>'switchData','lastTrip'=>'lastTime','lastTripDetail'=>'lastTimeDetailed'] as $method=>$kind){check($c->$method($ctVin)===$h->payload,'DTSP trip result retained');$expected=['vin'=>$ctVin];if($kind==='switchData'){$expected['userId']='synthetic-trip-user';}$last=count($h->paths)-1;check($h->paths[$last]==='/cheryAppData/vehicleTripRecord/'.$kind&&$h->bodies[$last]===$expected,'DTSP original trip route/body');}
 $before=count($h->paths);cheryTripReject(fn()=>$c->tripRecords($ctVin),'DTSP week remains unsupported');check(count($h->paths)===$before,'no guessed DTSP week path');
}
echo 'PASS: '.($count-$cheryTripBaseline)." Chery NTSP/DTSP trip checks\n";
