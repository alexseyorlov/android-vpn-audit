package local.vpnaudit;

import android.app.Activity;
import android.os.Bundle;
import android.net.*;
import android.widget.TextView;
import android.widget.ScrollView;
import android.content.pm.PackageManager;

import java.net.NetworkInterface;
import java.util.Collections;

public class MainActivity extends Activity {

    @Override
    public void onCreate(Bundle state) {
        super.onCreate(state);

        StringBuilder report = new StringBuilder();

        report.append("VPN AUDIT\n\n");
        report.append("App UID: ")
              .append(android.os.Process.myUid())
              .append("\n\n");

        ConnectivityManager cm =
            getSystemService(ConnectivityManager.class);

        Network active = cm.getActiveNetwork();

        NetworkCapabilities caps =
            cm.getNetworkCapabilities(active);

        report.append("=== ACTIVE NETWORK ===\n");

        report.append("VPN detected: ")
              .append(caps != null &&
                  caps.hasTransport(
                      NetworkCapabilities.TRANSPORT_VPN))
              .append("\n\n");

        report.append("=== VISIBLE NETWORKS ===\n");

        for (Network network : cm.getAllNetworks()) {

            report.append("Network: ")
                  .append(network)
                  .append("\n");

            report.append(cm.getNetworkCapabilities(network))
                  .append("\n");

            report.append(cm.getLinkProperties(network))
                  .append("\n\n");
        }

        report.append("=== INTERFACES ===\n");

        try {
            for (NetworkInterface iface :
                Collections.list(
                    NetworkInterface.getNetworkInterfaces())) {

                report.append(iface.getName())
                      .append(": ")
                      .append(Collections.list(
                          iface.getInetAddresses()))
                      .append("\n");
            }
        } catch (Exception e) {
            report.append(e).append("\n");
        }

        report.append("\n=== VPN PACKAGE ===\n");

        try {
            getPackageManager().getPackageInfo(
                "com.redshieldvpn.app", 0);

            report.append("Red Shield: VISIBLE\n");

        } catch (PackageManager.NameNotFoundException e) {

            report.append("Red Shield: NOT VISIBLE\n");
        }

        TextView text = new TextView(this);
        text.setTextSize(14);
        text.setPadding(24, 48, 24, 24);
        text.setTextIsSelectable(true);
        text.setText(report.toString());

        ScrollView scroll = new ScrollView(this);
        scroll.addView(text);

        setContentView(scroll);

        new Thread(() -> {
            StringBuilder result = new StringBuilder();
            result.append(System.lineSeparator());
            result.append("=== NETWORK ACCESS TEST ===");
            result.append(System.lineSeparator());

            for (Network network : cm.getAllNetworks()) {
                NetworkCapabilities nc =
                    cm.getNetworkCapabilities(network);

                if (nc != null && nc.hasTransport(
                        NetworkCapabilities.TRANSPORT_VPN)) {

                    result.append("VPN network: ")
                          .append(network)
                          .append(System.lineSeparator());

                    try (java.net.Socket socket =
                        network.getSocketFactory().createSocket()) {

                        socket.connect(
                            new java.net.InetSocketAddress(
                                "1.1.1.1", 443), 5000);

                        result.append("Connection: SUCCESS")
                              .append(System.lineSeparator());

                    } catch (Exception e) {
                        result.append("Connection: FAILED")
                              .append(System.lineSeparator())
                              .append(e.toString())
                              .append(System.lineSeparator());
                    }
                }
            }

            runOnUiThread(() ->
                text.append(result.toString()));

        }).start();

    }
}
