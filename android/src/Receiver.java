package local.band.ping;
import android.app.*;
import android.os.IBinder;
import android.content.Intent;
import java.net.*;
import java.util.*;
public class Receiver extends Service implements Runnable {
 static volatile String status="未启动";
 static volatile boolean running;
 static volatile long lastContact;
 static volatile String lastNote="暂未收到提醒";
 volatile DatagramSocket sock;
 volatile boolean closed;
 NotificationManager nm;
 public IBinder onBind(Intent i){return null;}
 Notification note(String channel,String text){
  return new Notification.Builder(this,channel).setSmallIcon(R.drawable.notification)
   .setCategory("alert".equals(channel)?Notification.CATEGORY_REMINDER:Notification.CATEGORY_SERVICE)
   .setContentTitle(getString(R.string.app_name)).setContentText(text).setAutoCancel(true).build();
 }
 public void onCreate(){
  super.onCreate();nm=getSystemService(NotificationManager.class);
  nm.createNotificationChannel(new NotificationChannel("service","运行状态",NotificationManager.IMPORTANCE_LOW));
  NotificationChannel c=new NotificationChannel("alert","完成提醒",NotificationManager.IMPORTANCE_HIGH);
  c.enableVibration(true);nm.createNotificationChannel(c);
  startForeground(1,note("service","正在接收局域网提醒"));
  new Thread(this).start();
 }
 public int onStartCommand(Intent i,int flags,int id){
  if(i!=null && "local.band.ping.TEST".equals(i.getAction())){
   new android.os.Handler(getMainLooper()).postDelayed(new Runnable(){public void run(){
    if(!closed)nm.notify(3,note("alert","手环同步测试"));
   }},10000);
  }
  return START_STICKY;
 }
 public void onDestroy(){running=false;closed=true;if(sock!=null)sock.close();status="已停止";super.onDestroy();}
 public void run(){
  String k=Main.key(this);
  Map<String,Long> seen=new HashMap<String,Long>();
  android.net.wifi.WifiManager wifi=getApplicationContext().getSystemService(android.net.wifi.WifiManager.class);
  android.net.wifi.WifiManager.MulticastLock lock=wifi==null?null:wifi.createMulticastLock("BandPing:discovery");
  String joined="";
  try(MulticastSocket d=new MulticastSocket(41862)){
   d.setSoTimeout(10000);
   sock=d;if(closed)return;status="接收中 · UDP 41862";running=true;
   while(!closed){
    boolean searching=System.currentTimeMillis()-lastContact>75000;
    if(lock!=null && searching!=lock.isHeld()){
     if(searching)lock.acquire();else lock.release();
    }
    if(searching){
     try{
      NetworkInterface n=NetworkInterface.getByName("wlan0");
      if(n!=null && !n.getInterfaceAddresses().toString().equals(joined)){
       d.joinGroup(new InetSocketAddress("239.255.41.86",41862),n);
       joined=n.getInterfaceAddresses().toString();
      }
     }catch(java.io.IOException ignored){}
    }
    DatagramPacket p=new DatagramPacket(new byte[1200],1200);
    try{d.receive(p);}catch(SocketTimeoutException timeout){continue;}
    if(!p.getAddress().isSiteLocalAddress())continue;
    long now=System.currentTimeMillis()/1000;
    String b=Wire.verify(k,new String(p.getData(),0,p.getLength(),"US-ASCII"),now);
    if(b==null)continue;
    if(!nm.areNotificationsEnabled()||nm.getNotificationChannel("alert").getImportance()==0){status="请在系统设置中允许完成提醒";continue;}
    lastContact=System.currentTimeMillis();
    if(!b.startsWith("ping:") && !b.startsWith("probe:")){
     String nonce=b.split(":")[2];
     Iterator<Long> it=seen.values().iterator();while(it.hasNext())if(it.next()<now-720)it.remove();
     if(!seen.containsKey(nonce)){
      String text=b.startsWith("test:")?"局域网测试成功":"Codex 已完成本轮回复";
      if(b.startsWith("note:")){
       try{text=Wire.title(k,b);}catch(Exception invalid){continue;}
       if(text==null)continue;
      }
      nm.notify(100+(nonce.hashCode() & 0x3fffffff),note("alert",text));seen.put(nonce,now);
      lastNote=text+"  "+android.text.format.DateFormat.format("HH:mm:ss",System.currentTimeMillis());
     }
    }
    byte[] ack=Wire.sign(k,"ack:"+b).getBytes("US-ASCII");
    try{d.send(new DatagramPacket(ack,ack.length,p.getSocketAddress()));}catch(java.io.IOException e){status="等待网络恢复";}
   }
  }catch(Exception e){if(!closed){status="接收失败，请停止后重试";stopSelf();}}
  finally{if(lock!=null && lock.isHeld())lock.release();}
 }
}
