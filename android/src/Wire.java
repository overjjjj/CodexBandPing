package local.band.ping;
import java.nio.charset.StandardCharsets;
import javax.crypto.Mac;
import javax.crypto.Cipher;
import javax.crypto.spec.GCMParameterSpec;
import java.util.Base64;
import java.util.Arrays;
import javax.crypto.spec.SecretKeySpec;
import java.security.MessageDigest;
public class Wire {
 static String sign(String key,String body)throws Exception{
  Mac m=Mac.getInstance("HmacSHA256");
  m.init(new SecretKeySpec(key.getBytes("US-ASCII"),"HmacSHA256"));
  StringBuilder s=new StringBuilder();
  for(byte b:m.doFinal(body.getBytes("US-ASCII")))s.append(Integer.toHexString(256+(b&255)).substring(1));
  return s.toString();
 }
 static String title(String k,String body)throws Exception{
  byte[] payload=Base64.getUrlDecoder().decode(body.split(":")[3]);
  if(payload.length<29)return null;
  byte[] key=MessageDigest.getInstance("SHA-256").digest(("band14:"+k).getBytes("US-ASCII"));
  Cipher c=Cipher.getInstance("AES/GCM/NoPadding");
  c.init(Cipher.DECRYPT_MODE,new SecretKeySpec(key,"AES"),new GCMParameterSpec(128,Arrays.copyOf(payload,12)));
  c.updateAAD(body.substring(0,body.lastIndexOf(':')).getBytes("US-ASCII"));
  return new String(c.doFinal(payload,12,payload.length-12),"UTF-8");
 }
 static String verify(String k,String msg,long now)throws Exception{
  if(!msg.matches("(test|done|ping|probe):[0-9]{10}:[a-f0-9]{24}:[a-f0-9]{64}") &&
     !msg.matches("note:[0-9]{10}:[a-f0-9]{24}:[A-Za-z0-9_-]{39,900}={0,2}:[a-f0-9]{64}"))return null;
  String body=msg.substring(0,msg.lastIndexOf(':'));
  if(Math.abs(now-Long.parseLong(body.split(":")[1]))>60)return null;
  return MessageDigest.isEqual(msg.getBytes(StandardCharsets.US_ASCII),(body+":"+sign(k,body)).getBytes(StandardCharsets.US_ASCII))?body:null;
 }
}
