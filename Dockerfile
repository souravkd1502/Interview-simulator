FROM livekit/livekit-server:v1.9.8
COPY docker/livekit.yaml /etc/livekit.yaml
ENTRYPOINT ["/livekit-server", "--config", "/etc/livekit.yaml"]
