package de.vw.mib.asl.internal.androidcontrol.service.impl;

import java.lang.ref.WeakReference;
import java.util.Map;
import java.util.WeakHashMap;
import de.vw.mib.asl.androidcontrolcommons.services.LoggerFacade;
import de.vw.mib.asl.baseservice.androidcontrol.AndroidControlBaseServiceAPI;
import de.vw.mib.genericevents.ThreadSwitchingTarget;
import de.vw.mib.timer.Timer;
import de.vw.mib.timer.TimerManager;

public class StatusChangedTimeoutableResponseImpl extends StatusChangedResponseImpl {
    private static final Map<AndroidControlClientApiRequestService, WeakReference<StatusChangedTimeoutableResponseImpl>> owners = new WeakHashMap<AndroidControlClientApiRequestService, WeakReference<StatusChangedTimeoutableResponseImpl>>();
    private final TimerAppEntryTransactionTimed appEntryTransactionTimer;
    private boolean isHandled;
    private boolean timeoutReported;

    public StatusChangedTimeoutableResponseImpl(AndroidControlBaseServiceAPI.Response response, LoggerFacade logger, AndroidControlClientApiRequestService requests, TimerManager timers, ThreadSwitchingTarget target) {
        super(response, logger, requests);
        appEntryTransactionTimer = new TimerAppEntryTransactionTimed(timers, target);
        StatusChangedTimeoutableResponseImpl previous;
        synchronized (owners) {
            WeakReference<StatusChangedTimeoutableResponseImpl> reference = owners.put(requests, new WeakReference<StatusChangedTimeoutableResponseImpl>(this));
            previous = reference == null ? null : reference.get();
        }
        if (previous != null) previous.retire();
        appEntryTransactionTimer.run(this::handleRSIResponseTimeout);
    }

    private boolean isCurrent() {
        synchronized (owners) {
            WeakReference<StatusChangedTimeoutableResponseImpl> reference = owners.get(clientApiRequests);
            return reference != null && reference.get() == this;
        }
    }

    private void finish() {
        isHandled = true;
        appEntryTransactionTimer.cancel();
        synchronized (owners) {
            WeakReference<StatusChangedTimeoutableResponseImpl> reference = owners.get(clientApiRequests);
            if (reference != null && reference.get() == this) owners.remove(clientApiRequests);
        }
    }

    private synchronized void retire() {
        if (isHandled) return;
        finish();
        response.request_finished_error();
    }

    private synchronized void handleRSIResponseTimeout() {
        if (isHandled || timeoutReported || !isCurrent()) return;
        timeoutReported = true;
        logger.warn(getClass().getSimpleName(), "AppEntryTransaction timeout; awaiting the original transaction result.");
    }

    public synchronized void statusChanged(String status) {
        if (isHandled || !isCurrent()) return;
        if ("success".equals(status) || "failed".equals(status)) finish();
        super.statusChanged(status);
    }

    public synchronized void failed() {
        if (isHandled || !isCurrent()) return;
        finish();
        super.failed();
    }

    private final class TimerAppEntryTransactionTimed {
        private final Timer timer;
        private final ThreadSwitchingTarget target;

        TimerAppEntryTransactionTimed(TimerManager timers, ThreadSwitchingTarget target) {
            this.timer = timers.createTimer("appEntryTransactionTimed");
            this.target = target;
            timer.setDelay(15000L);
            timer.setRepeat(false);
        }

        void run(Runnable action) {
            if (timer.isRunning()) timer.stop();
            timer.setRunnable(action, target);
            timer.start();
        }

        void cancel() {
            if (timer.isRunning()) timer.stop();
        }
    }
}
