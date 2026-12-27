# The autoscaler of frontend: a demo

[`hpa-frontend.yaml`](hpa-frontend.yaml) is an autoscaler (HPA, *HorizontalPodAutoscaler*): every 15 s Kubernetes looks at how much CPU the pods of `frontend` use, as a share of what they reserve, and changes how many there are to keep it near 80 %, between 2 and 8. The readings come from metrics-server, which kind has at rest and AKS brings.

**It is out of the experiment:** pods that come and go would change what is measured ([ADR 0034](../docs/adr/0034-the-demo-of-the-autoscaler.md)). What it did with the same load without it and with it, and how it fails: [the note](../docs/notas/autoscaling.md).

**A small example.** The app of each pod reserves 100m. If two pods use 90m each, they are at 90 %: it asks for 2 × 90 / 80 = 2.25 pods, rounded up to 3. It adds pods at once, and takes them away only when it hasn't needed them for 5 minutes.

## See it work

In kind, with scenario D, whose app reserves CPU. The load goes up in three steps of 2 min, after a warm-up at the first one:

```sh
python3 argocd/scenario.py up boutique-d
kubectl create -n boutique-d -f autoscaling/hpa-frontend.yaml
WARMUP=1m RATES=20,60,100 k6/run.sh boutique-d hpa calibration      # ~7 min
```

Meanwhile, in another terminal, the share that it reads and the pods that it asks for:

```sh
kubectl get hpa frontend -n boutique-d --watch
```

On 27 December 2026 it asked for 2 pods at 20 page loads a second, 4 at 60 and 6 at 100, and began to take them away 5 minutes after the load.

At the end `k6/run.sh` says that the run isn't valid, and is right: with more pods, D isn't what git says. To take it down:

```sh
python3 argocd/scenario.py down boutique-d
```
