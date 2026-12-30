FROM alpine:3.20
RUN apk add --no-cache dnsmasq
# The hospital name points to the server; every other name goes to the public resolvers
CMD exec dnsmasq --keep-in-foreground --log-facility=- --no-resolv --bind-interfaces \
  --listen-address="$SERVER_IP" --address="/$DOMAIN/$SERVER_IP" --server=1.1.1.1 --server=8.8.8.8
