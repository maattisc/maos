package com.maos.launcher;

import android.app.admin.DeviceAdminReceiver;

/**
 * Device admin component: maOS becomes the device owner (the phone shows only
 * maOS, see Kiosk) from a computer, maOS Admin by cable
 * ("dpm set-device-owner").
 */
public class AdminReceiver extends DeviceAdminReceiver { }
