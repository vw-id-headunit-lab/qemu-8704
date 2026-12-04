echo 'ORIGINAL_RSI_PLATFORM_BEGIN'
PLATFORM_READY=false
$BB cp /platform-readiness.py /mnt/agl/tmp/bench-readiness.py || return 1
ready() {
    $BB chroot /mnt/agl /usr/bin/python3 /tmp/bench-readiness.py "$@"
}
network_ready() {
    $BB awk '$1 == "fd537cb803830003000000000000f108" && $6 == "eth0.3" && ($5 == "00" || $5 == "80") {ok=1} END {exit !ok}' /proc/net/if_inet6
}
registry_ready() {
    $BB kill -0 "$REGISTRY_PID" 2>/dev/null || return 1
    $BB awk '$2 == "00000000000000000000000001000000:0050" && $4 == "0A" {ok=1} END {exit !ok}' /proc/net/tcp6
}
wait_prerequisite() {
    name=$1
    count=0
    while [ "$count" -lt 100 ]; do
        if "${name}_ready"; then echo "PLATFORM_READY_CHECK=$name"; return 0; fi
        if [ "$name" = registry ] && ! $BB kill -0 "$REGISTRY_PID" 2>/dev/null; then
            echo 'PLATFORM_READY_FAILED=registry process exited'; return 1
        fi
        count=$((count + 1))
        $BB usleep 100000
    done
    echo "PLATFORM_READY_FAILED=$name timeout"
    return 1
}
$BB modprobe ipv6
$BB modprobe virtio_net
DOMAIN_LINK=
for net in /sys/class/net/*; do
 if [ "$($BB cat "$net/address")" = '52:54:00:87:04:01' ]; then DOMAIN_LINK=${net##*/};fi
done
if [ -n "$DOMAIN_LINK" ]; then
 [ "$DOMAIN_LINK" = eth0.3 ] || $BB ip link set "$DOMAIN_LINK" name eth0.3
 $BB sh /domain-network </dev/null >/mnt/agl/tmp/domain-network.log 2>&1 3>&- &
 echo "DOMAIN_NETWORK_SUPERVISOR=$!"
else
 $BB modprobe dummy
 $BB ip link add eth0.3 type dummy
fi
$BB ip link set eth0.3 up
$BB ip addr add 10.87.4.1/24 dev eth0.3
$BB ip -6 addr add fd53:7cb8:383:3::f108/64 dev eth0.3
wait_prerequisite network || return 1
echo 'REGISTRY_BENCH_IPV6'
$BB ip -6 addr show dev eth0.3
$BB cat > /mnt/agl/tmp/bench-rsi-services <<'SERVICES'
language:system
vehicledynamics:car
usermanagement:auth
displaymanagement:system
parking:car
SERVICES
$BB mount -o bind /mnt/agl/tmp/bench-rsi-services /mnt/agl/lge/app_ro/sai/mockup/services
echo 'RSI_MOCKUP_SERVICES_RAM_OVERRIDE'
for name in settings strategies components requestedSettings changeTransactions; do
    if [ -f "/bench-language-$name.json" ]; then
        $BB cp "/bench-language-$name.json" "/mnt/agl/tmp/bench-language-$name.json"
        $BB mount -o bind "/mnt/agl/tmp/bench-language-$name.json" "/mnt/agl/lge/app_ro/sai/mockup/language/$name.json"
    fi
done
if [ -f /welcome-fixtures.tar ]; then
    $BB mkdir -p /mnt/agl/tmp/bench-full-mockup /mnt/agl/tmp/bench-spec
    $BB cp -a /mnt/agl/lge/app_ro/sai/mockup/. /mnt/agl/tmp/bench-full-mockup/
    $BB tar -xf /welcome-fixtures.tar -C /mnt/agl/tmp/bench-full-mockup
    if [ -f /bench-official-vin ]; then
        $BB cp /bench-official-vin /mnt/agl/tmp/bench-official-vin || return 1
        $BB chmod 0600 /mnt/agl/tmp/bench-official-vin
        $BB cp /car-identity.py /mnt/agl/tmp/car-identity.py || return 1
        $BB chroot /mnt/agl /usr/bin/python3 /tmp/car-identity.py /tmp/bench-official-vin || return 1
        echo 'vehicleinformation:car' >> /mnt/agl/tmp/bench-full-mockup/services
    fi
    $BB cat >> /mnt/agl/tmp/bench-full-mockup/services <<'WELCOME_SERVICES'
useraccount:auth
onlineservicedisclaimer:system
displayintentcenter:system
hvac:car
Time:system
wifi:system
WELCOME_SERVICES
    $BB mount -o bind /mnt/agl/tmp/bench-full-mockup /mnt/agl/lge/app_ro/sai/mockup
    $BB cp -a /mnt/agl/lge/app_ro/sai/spec/. /mnt/agl/tmp/bench-spec/
    $BB cp /vehicle-rsi-setup.py /mnt/agl/tmp/vehicle-rsi-setup.py
    $BB chroot /mnt/agl /usr/bin/python3 /tmp/vehicle-rsi-setup.py \
        /tmp/bench-spec/viwi.service.vehicledynamics/viwi.service.vehicledynamics-0.2.2.json || return 1
    if [ ! -d /mnt/agl/tmp/bench-spec/viwi.service.onlineservicedisclaimer ]; then
    $BB mkdir -p /mnt/agl/tmp/bench-spec/viwi.service.onlineservicedisclaimer
    $BB cp /mnt/agl/tmp/bench-spec/viwi.service.disclaimerinfo/viwi.service.disclaimerinfo-0.0.4.json /mnt/agl/tmp/bench-spec/viwi.service.onlineservicedisclaimer/viwi.service.onlineservicedisclaimer-0.0.4.json
    fi
    $BB mount -o bind /mnt/agl/tmp/bench-spec /mnt/agl/lge/app_ro/sai/spec
    echo 'WELCOME_MOCKUP_AND_ORIGINAL_SPEC_ALIAS_IN_RAM'
fi
$BB chroot /mnt/agl /bin/sh -c '
    export LD_LIBRARY_PATH=/lge/app_ro/lib64:/usr/lib64:/usr/lib:/lib
    cd /lge/app_ro/sai
    if [ -f /tmp/libegl-forward-trace.so ]; then
        export LD_PRELOAD=/tmp/libegl-forward-trace.so
        export BENCH_MISSING_IOCTL_BACKOFF_MS=10
    fi
    exec ./MIB_ServiceRegistryApp
' >/mnt/agl/tmp/registry.log 2>&1 &
REGISTRY_PID=$!
wait_prerequisite registry || return 1
$BB chroot /mnt/agl /bin/sh -c '
    export LD_LIBRARY_PATH=/lge/app_ro/lib64:/usr/lib64:/usr/lib:/lib
    cd /lge/app_ro/sai
    exec /lge/app_ro/bin/rsi-mockup
' >/mnt/agl/tmp/rsi-mockup.log 2>&1 &
RSI_MOCKUP_PID=$!
until ready services --pid "$REGISTRY_PID" --pid "$RSI_MOCKUP_PID"; do
    $BB kill -0 "$REGISTRY_PID" 2>/dev/null && $BB kill -0 "$RSI_MOCKUP_PID" 2>/dev/null || return 1
    $BB usleep 100000
done
$BB cp /navigation-log.py /mnt/agl/tmp/navigation-log.py || return 1
$BB cp /online-service.py /mnt/agl/tmp/online-service.py || return 1
$BB chroot /mnt/agl /usr/bin/python3 /tmp/online-service.py </dev/null >/mnt/agl/tmp/online-service-launch.log 2>&1 &
$BB cp /permission-service.py /mnt/agl/tmp/permission-service.py || return 1
$BB chroot /mnt/agl /usr/bin/python3 /tmp/permission-service.py </dev/null >/mnt/agl/tmp/permission-service-launch.log 2>&1 &
for pid in "$REGISTRY_PID" "$RSI_MOCKUP_PID"; do
    echo "ORIGINAL_RSI_PID=$pid"
    if [ -f "/proc/$pid/status" ]; then
        $BB head -n 3 "/proc/$pid/status"
    else
        wait "$pid"
        echo "ORIGINAL_RSI_PROCESS_EXIT=$?"
    fi
done
echo 'RSI_LISTENERS_BEGIN'
$BB netstat -lntp
echo 'RSI_LISTENERS_END'
echo 'ORIGINAL_RSI_PLATFORM_END'
PLATFORM_READY=true
