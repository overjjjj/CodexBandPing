package local.band.ping;
import android.content.*;
public class Boot extends BroadcastReceiver {
 public void onReceive(Context c,Intent i){
  if(Intent.ACTION_BOOT_COMPLETED.equals(i.getAction()) &&
     c.getSharedPreferences("local",0).getBoolean("resume",false)){
   try{c.startForegroundService(new Intent(c,Receiver.class));}
   catch(IllegalStateException e){/* System restricted background startup. */}
  }
 }
}
