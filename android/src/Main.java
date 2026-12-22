package local.band.ping;
import android.app.*;
import android.os.Bundle;
import android.content.*;
import android.widget.*;
import android.view.*;
import java.util.*;
import java.net.*;
import java.security.SecureRandom;

public class Main extends Activity {
 TextView ip,state,last,secret;
 Button start,stop;
 static String key(Context c){
  SharedPreferences p=c.getSharedPreferences("local",0);
  String k=p.getString("key",null);
  if(k==null){
   k=String.format(Locale.US,"%016X",new SecureRandom().nextLong());
   p.edit().putString("key",k).apply();
  }
  return k;
 }
 int dp(int v){return (int)(v*getResources().getDisplayMetrics().density);}
 TextView line(LinearLayout l,String s,int size){
  TextView v=new TextView(this);v.setText(s);v.setTextSize(size);v.setPadding(0,dp(6),0,dp(6));
  v.setTextColor(size>15?0xff133832:0xff48665f);l.addView(v);return v;
 }
 Button action(LinearLayout l,String text,boolean primary){
  Button b=new Button(this);b.setText(text);b.setTextSize(16);b.setMinHeight(dp(54));
  b.setTextColor(primary?0xffffffff:0xff005c50);
  b.setBackgroundTintList(android.content.res.ColorStateList.valueOf(primary?0xff006659:0xffdeeee9));
  l.addView(b);return b;
 }
 void section(LinearLayout l,String text){
  TextView v=line(l,text,18);v.setTypeface(null,1);v.setPadding(0,dp(18),0,dp(2));
 }
 protected void onCreate(Bundle b){
  super.onCreate(b);
  getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
  ScrollView sc=new ScrollView(this);LinearLayout l=new LinearLayout(this);
  l.setOrientation(LinearLayout.VERTICAL);int m=(int)(24*getResources().getDisplayMetrics().density);l.setPadding(m,m,m,m);sc.addView(l);setContentView(sc);
  sc.setBackgroundColor(0xfff7faf9);getWindow().setStatusBarColor(0xff104c43);
  line(l,"手环提醒",26).setTypeface(null,1);
  state=line(l,"正在检查连接",17);state.setTextColor(0xff006659);
  final Intent i=new Intent(this,Receiver.class);
  start=action(l,"开启接收",true);
  stop=action(l,"停止接收",false);
  start.setOnClickListener(new View.OnClickListener(){public void onClick(View v){
   if(android.os.Build.VERSION.SDK_INT>=33 && checkSelfPermission("android.permission.POST_NOTIFICATIONS")!=0){
    requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"},5);return;
   }
   getSharedPreferences("local",0).edit().putBoolean("resume",true).apply();
   startForegroundService(i);
  }});

  stop.setOnClickListener(new View.OnClickListener(){public void onClick(View v){getSharedPreferences("local",0).edit().putBoolean("resume",false).apply();stopService(i);}});
  section(l,"最近一次提醒");
  last=line(l,Receiver.lastNote,16);
  section(l,"局域网配对");
  ip=line(l,"",16);
  secret=line(l,"",20);secret.setTypeface(android.graphics.Typeface.MONOSPACE);secret.setVisibility(View.GONE);
  final Button reveal=action(l,"显示配对码",false);
  reveal.setOnClickListener(new View.OnClickListener(){public void onClick(View v){
   boolean show=secret.getVisibility()!=View.VISIBLE;
   secret.setText(show?key(Main.this).replaceAll("(.{4})(?!$)","$1 "):"");
   secret.setVisibility(show?View.VISIBLE:View.GONE);reveal.setText(show?"隐藏配对码":"显示配对码");
  }});
  section(l,"手环设置");
  line(l,"在小米运动健康的自定义应用通知中勾选「手环提醒」。项目和对话请在电脑上选择。",14);
  Button health=action(l,"打开小米运动健康",false);
  health.setOnClickListener(new View.OnClickListener(){public void onClick(View v){
   Intent open=new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER).setPackage("com.mi.health");
   try{startActivityForResult(open,12);}
   catch(ActivityNotFoundException e){Toast.makeText(Main.this,"未找到国内版小米运动健康入口",Toast.LENGTH_LONG).show();}
  }});
  Button test=action(l,"10 秒后发送手环测试通知",false);
  test.setOnClickListener(new View.OnClickListener(){public void onClick(View v){
   if(!Receiver.running){
    Toast.makeText(Main.this,"请先开启接收",Toast.LENGTH_SHORT).show();return;
   }
   startService(new Intent(Main.this,Receiver.class).setAction("local.band.ping.TEST"));
   Toast.makeText(Main.this,"请锁屏，10 秒后检查手环",Toast.LENGTH_SHORT).show();
  }});
  line(l,"允许后台自启动，将省电策略设为无限制。停止接收后，重启也会保持关闭。",14);
 }
 int ticks;
 Runnable refresh=new Runnable(){public void run(){
  boolean active=Receiver.running;
  boolean online=active && System.currentTimeMillis()-Receiver.lastContact<75000;
  state.setText(active?(online?"电脑已连接 · 正在接收":"接收已开启 · 等待电脑连接"):Receiver.status);
  last.setText(Receiver.lastNote);
  start.setVisibility(active?View.GONE:View.VISIBLE);stop.setVisibility(active?View.VISIBLE:View.GONE);
  if(++ticks%5==0)updateAddress();
  state.postDelayed(this,1000);
 }};
 protected void onPause(){state.removeCallbacks(refresh);super.onPause();}
 protected void onResume(){
  super.onResume();refresh.run();updateAddress();
 }
 void updateAddress(){String s="";
  try{for(NetworkInterface n:Collections.list(NetworkInterface.getNetworkInterfaces()))
   for(InetAddress a:Collections.list(n.getInetAddresses()))
    if(a instanceof Inet4Address && a.isSiteLocalAddress())s+=n.getName()+"   "+a.getHostAddress()+"\n";
  }catch(Exception e){}
  ip.setText(s.isEmpty()?"请连接 Wi-Fi 后重新打开":s.trim());
 }
}
