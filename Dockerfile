FROM livekit/livekit-server:v1.14.1
COPY docker/livekit.yaml /etc/livekit.yaml
ENTRYPOINT ["/livekit-server", "--config", "/etc/livekit.yaml"]
