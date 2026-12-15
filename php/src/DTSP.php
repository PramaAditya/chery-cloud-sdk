<?php
declare(strict_types=1);
namespace CheryVehicleSDK;
/** DTSP wire translation; only the audited six command families are accepted. */
final class DTSP {
 public const BASE='https://cloudrivechery.mychery.com:443';
 public const APP_ID='356309228802482809';
 public const SECRET='Zm4LAgCQ1ArUG0lJD1RGxDSj1Q4x3ZiRYUaxgCypOCtt4dV48ruIgXJfZQSi3AKk';
 public static function envelope(array $body,string $requestId,string $appId=self::APP_ID,string $secret=self::SECRET): array {
  $v=['appId'=>$appId,'data'=>Crypto::json((object)$body),'requestId'=>$requestId,'version'=>'0100'];ksort($v,SORT_STRING);
  $s='';foreach($v as $k=>$value){$s.=$k.'='.$value.'&';}$s.='secretKey='.$secret;$v['sign']=strtoupper(base64_encode(hash('sha256',$s,true)));return $v;
 }
 public static function control(string $action,array $params): array {
  $suffix='';$map=[];
  if(in_array($action,['lock','unlock'],true)){$suffix='doorState';$map=['lockType'=>'doorState'];}
  elseif($action==='engine'||str_starts_with($action,'engine_')){$suffix='engineState';$map=['controlType'=>'engineState','times'=>'engineTime'];}
  elseif($action==='window'||str_starts_with($action,'window_')){if(count($params)!==1||!isset(['0'=>'0','1'=>'3','2'=>'1','3'=>'2'][(string)($params['controlType']??'')])){throw new SdkException('DTSP individual window or mode unsupported');}return ['/cheryAppControl/vehicleRemoteControl/vehicleCommand/windowState',['windowState'=>['0'=>'0','1'=>'3','2'=>'1','3'=>'2'][$params['controlType']]]];}
  elseif($action==='tailgate'||str_starts_with($action,'tailgate_')){$suffix='liftgateOperateState';$map=['controlType'=>'liftgateOperateState'];}
  elseif($action==='find_car'){if(count($params)!==1||($params['controlType']??null)!==3){throw new SdkException('DTSP supports combined find-car only');}return ['/cheryAppControl/vehicleRemoteControl/vehicleCommand/findCar',[]];}
  elseif($action==='seat'){$suffix='airState';$map=['times'=>'airTime','mSeatHeating'=>'dSeatHeatingState','pSeatHeating'=>'pSeatHeatingState','mSeatAiry'=>'dSeatVentilateState','pSeatAiry'=>'pSeatVentilateState','blSeatHeating'=>'lSeatHeatingState2','brSeatHeating'=>'rSeatHeatingState2','bmSeatHeating'=>'mSeatHeatingState2','blSeatAiry'=>'lSeatVentilateState2','brSeatAiry'=>'rSeatVentilateState2','bmSeatAiry'=>'mSeatVentilateState2'];if($params===[]||(count($params)===1&&array_key_exists('times',$params))){throw new SdkException('DTSP seat requires at least one seat intent');}}
  elseif($action==='air'){$suffix='airState';$map=['airType'=>'airType','airControlType'=>'airState','temperature'=>'airTemperature','times'=>'airTime','airPurControlType'=>'airPurification','frontDefrosting'=>'fWinHeatingState','backDefrosting'=>'rWinHeatingState','mSeatHeating'=>'dSeatHeatingState','pSeatHeating'=>'pSeatHeatingState','mSeatAiry'=>'dSeatVentilateState','pSeatAiry'=>'pSeatVentilateState','blSeatHeating'=>'lSeatHeatingState2','brSeatHeating'=>'rSeatHeatingState2','bmSeatHeating'=>'mSeatHeatingState2','blSeatAiry'=>'lSeatVentilateState2','brSeatAiry'=>'rSeatVentilateState2','bmSeatAiry'=>'mSeatVentilateState2'];}
  else{throw new SdkException('Control is not adapted for DTSP');}
  $out=[];foreach($params as $k=>$v){if(!isset($map[$k])){throw new SdkException('Control field is not adapted for DTSP');}if(in_array($action,['air','seat'],true)&&$k!=='temperature'){$s=(string)$v;if($action==='seat'&&!is_string($v)&&!is_int($v)){throw new SdkException('DTSP seat fields require canonical integers');}if(!preg_match('/^-?(0|[1-9][0-9]*)$/D',$s)||(string)(int)$s!==$s){throw new SdkException('DTSP air field requires canonical integer');}if($action==='seat'&&$k==='times'&&(int)$s<=0){throw new SdkException('DTSP seat times must be positive');}$v=in_array($k,['airType','airControlType'],true)?(int)$s:$s;}if($action==='seat'&&$k!=='times'){$v=(string)STSP::seatGrade($params[$k],3);}$out[$map[$k]]=$v;}
  if ($action==='air' && ($out['airState']??null)===0) {
   $out+=['airTemperature'=>'24','airTime'=>'10'];
  }
  return ['/cheryAppControl/vehicleRemoteControl/vehicleCommand/'.$suffix,$out];
 }
 public static function result(mixed $body,CommandTicket $ticket): CommandResult {
  $pending=new CommandResult('pending');if(!is_array($body)||$ticket->seq===''||($body['seq']??null)!==$ticket->seq||($body['vin']??null)!==$ticket->vin){return $pending;}
  $code=(string)($body['result']??'');if(!preg_match('/^-?[0-9]+$/D',$code)){return $pending;}$time=(string)($body['time']??'');
  $message=is_string($body['codeMsg']??null)?$body['codeMsg']:'';
  if($code==='0'){return new CommandResult((string)($body['asyncLater']??'')==='1'||(string)($body['num']??'')==='0'?'intermediate':'success',$code,$time,[],$message);}
  return new CommandResult('failed',$code,$time,is_array($body['codeList']??null)?$body['codeList']:[],$message);
 }
}
