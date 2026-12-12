# Runnable examples

## Online Python consumer

[`chip8_online_consumer.py`](chip8_online_consumer.py) runs a short CHIP-8
program and counts the selected emissions as they arrive. It also reports
execution, evidence fulfillment, Python delivery, recorder finalization, and
publication separately. Recording is optional.

Install Python 3.12 or newer, the GlassVM facade, and the CHIP-8 provider:

```sh
python -m pip install 'glassvm==0.4.0' 'glassvm-machines[all]==0.3.4'
```

Run the example:

```sh
python docs/examples/chip8_online_consumer.py
```

To also persist and publish the selected evidence, pass a destination that
does not already exist:

```sh
python docs/examples/chip8_online_consumer.py --record runs/chip8-example
```

## Cross-machine consumers

The paper includes two larger consumer demonstrations: [Glass
Garden](../paper/experiments/glass_garden.py) incrementally summarizes selected
events and frame fingerprints, while [Glass
Relay](../paper/experiments/glass_relay.py) applies a shared input-response
protocol across the three machines. Their experiment fixtures and protocols
remain with the paper evaluation sources.
