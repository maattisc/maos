package com.maos.launcher;

import java.util.ArrayList;
import java.util.List;

/**
 * Who is player 1, 2, 3 or 4 (docs/CONTROLLERS.md, "Players"): the one rule
 * of maOS, here and on the Dock (dock/pads.py, seated). A controller is known
 * by what it is, never by its place in a list. Out of a game, the seats follow
 * the list, the console's own controller first (the one it wears: the G8).
 * Held (a game is on), everyone keeps their seat, even away; a newcomer takes
 * the first one that nobody here has, never the console's own.
 */
final class Seats {

    static final int PLAYERS = 4;

    private List<String> seats = new ArrayList<>();

    /** The controllers here now, by their ids; own: the console's own one, or null. */
    synchronized void settle(List<String> here, boolean held, String own) {
        if (!held) {
            seats = new ArrayList<>(here);
            if (seats.remove(own)) seats.add(0, own);
            return;
        }
        for (String id : here) {
            if (seats.contains(id)) continue;
            int empty = 0;
            while (empty < seats.size() && (here.contains(seats.get(empty)) || seats.get(empty).equals(own))) empty++;
            if (empty < seats.size()) seats.set(empty, id);
            else seats.add(id);
        }
    }

    /** 0 to 3, or -1: no player's (away since before, or a fifth one). */
    synchronized int of(String id) {
        int at = seats.indexOf(id);
        return at < PLAYERS ? at : -1;
    }
}
