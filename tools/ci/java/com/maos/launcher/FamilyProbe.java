package com.maos.launcher;

import java.io.BufferedReader;
import java.io.File;
import java.io.IOException;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.Map;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * FamilyProbe: the console's FamilySaves on a PC, driven by
 * tools/ci/family-test.py: java ... FamilyProbe <home> <server> <key>. One
 * JSON command per line, one JSON answer. "cut": the network fails, "before"
 * a save leaves or once it is "sent" (the answer is lost). "during": a file
 * written while the next save is on its way here (a game that saves).
 */
public final class FamilyProbe {
    private static String cut = "";
    private static JSONObject during;
    private static boolean mayTake = true;

    public static void main(String[] args) throws Exception {
        File home = new File(args[0]);
        FamilySaves family = new FamilySaves(home, new File(home, "old"), (method, path, body, headers) -> {
            if (cut.equals("before") && method.equals("PUT")) throw new IOException("cut");
            byte[] got = call(args[1] + path, args[2], method, body, headers);
            if (cut.equals("sent") && method.equals("PUT")) throw new IOException("answer lost");
            if (during != null && method.equals("GET") && !path.endsWith("/saves")) {
                JSONObject d = during;
                during = null;
                if (d.has("play")) FamilySaves.playing = d.getString("play");
                if (d.has("path")) java.nio.file.Files.write(new File(home, "saves/" + d.getString("path")).toPath(), d.getString("data").getBytes(StandardCharsets.UTF_8));
            }
            return got;
        }, () -> mayTake);
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        for (String line; (line = in.readLine()) != null; ) {
            JSONObject c = new JSONObject(line), out = new JSONObject();
            cut = c.optString("cut");
            during = c.optJSONObject("during");
            mayTake = !c.optBoolean("docked");
            try {
                switch (c.getString("do")) {
                    case "sync": {
                        Map<String, String> members = new HashMap<>();
                        for (String p : c.getJSONObject("members").keySet()) members.put(p, c.getJSONObject("members").getString(p));
                        out.put("removed", new JSONArray(family.sync(members)));
                        break;
                    }
                    case "before": {
                        JSONObject save = family.before(c.getString("profile"), c.getString("member"), c.getString("game"));
                        out.put("save", save == null ? JSONObject.NULL : save);
                        break;
                    }
                    case "choose":
                        family.choose(c.getString("profile"), c.getString("member"), c.getString("game"), c.getString("version"), c.getString("from"));
                        break;
                    case "deleted": family.deleted(c.getString("profile"), c.getString("file")); break;
                    case "playing": FamilySaves.playing = c.isNull("game") ? null : c.getString("game"); break;
                    case "systems": out.put("systems", new JSONObject(FamilySaves.SYSTEMS)); break;
                    default: throw new IllegalArgumentException(line);
                }
            } catch (IOException e) {
                out.put("error", e.toString());
            }
            System.out.println(out);
        }
    }

    private static byte[] call(String url, String key, String method, byte[] body, Map<String, String> headers) throws IOException {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        c.setRequestMethod(method);
        c.setRequestProperty("Authorization", "Bearer " + key);
        for (Map.Entry<String, String> h : headers.entrySet()) c.setRequestProperty(h.getKey(), h.getValue());
        if (body != null) {
            c.setDoOutput(true);
            c.getOutputStream().write(body);
        }
        if (c.getResponseCode() / 100 != 2) throw new FamilySaves.Refused(c.getResponseCode());
        return c.getInputStream().readAllBytes();
    }
}
