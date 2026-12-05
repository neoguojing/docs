```
model_config = ModelConfig(model='/home/neo/.cache/huggingface/hub/models--cyankiwi--gemma-4-31B-it-AWQ-4bit/snapshots/6f1b616c64bca2a05d67fdd6437c5500a8509327',
model_weights='',
runner='auto',
convert='auto',
tokenizer='/home/neo/.cache/huggingface/hub/models--cyankiwi--gemma-4-31B-it-AWQ-4bit/snapshots/6f1b616c64bca2a05d67fdd6437c5500a8509327',
tokenizer_mode='auto',
trust_remote_code=False,
dtype=torch.float16,
seed=0,
hf_config=Gemma4Config {
 "architectures": [
 "Gemma4ForConditionalGeneration"
 ],
 "audio_config": null,
 "audio_token_id": 258881,
 "boa_token_id": 256000,
 "boi_token_id": 255999,
 "dtype": "float16",
 "eoa_token_id": 258883,
 "eoa_token_index": 258883,
 "eoi_token_id": 258882,
 "eos_token_id": [
 1,
 106
 ],
 "image_token_id": 258880,
 "initializer_range": 0.02,
 "model_type": "gemma4",
 "quantization_config": {
 "config_groups": {
 "group_0": {
 "format": "pack-quantized",
 "input_activations": null,
 "output_activations": null,
 "targets": [
 "Linear"
 ],
 "weights": {
 "actorder": null,
 "block_structure": null,
 "dynamic": false,
 "group_size": 32,
 "num_bits": 4,
 "observer": "mse",
 "observer_kwargs": {},
 "scale_dtype": null,
 "strategy": "group",
 "symmetric": false,
 "type": "int",
 "zp_dtype": "torch.int8"
 }
 }
 },
 "format": "pack-quantized",
 "global_compression_ratio": null,
 "ignore": [
 "model.vision_tower.patch_embedder.input_proj",
 "model.vision_tower.encoder.layers.0.self_attn.q_proj.linear",
 "model.vision_tower.encoder.layers.0.self_attn.k_proj.linear",
 "model.vision_tower.encoder.layers.0.self_attn.v_proj.linear",
 "model.vision_tower.encoder.layers.0.self_attn.o_proj.linear",
 "model.vision_tower.encoder.layers.0.mlp.gate_proj.linear",
 "model.vision_tower.encoder.layers.0.mlp.up_proj.linear",
 "model.vision_tower.encoder.layers.0.mlp.down_proj.linear",
 "model.vision_tower.encoder.layers.1.self_attn.q_proj.linear",
 "model.vision_tower.encoder.layers.1.self_attn.k_proj.linear",
 "model.vision_tower.encoder.layers.1.self_attn.v_proj.linear",
 "model.vision_tower.encoder.layers.1.self_attn.o_proj.linear",
 "model.vision_tower.encoder.layers.1.mlp.gate_proj.linear",
 "model.vision_tower.encoder.layers.1.mlp.up_proj.linear",
 "model.vision_tower.encoder.layers.1.mlp.down_proj.linear",
 "model.vision_tower.encoder.layers.2.self_attn.q_proj.linear",
 "model.vision_tower.encoder.layers.2.self_attn.k_proj.linear",
 "model.vision_tower.encoder.layers.2.self_attn.v_proj.linear",
 "model.vision_tower.encoder.layers.2.self_attn.o_proj.linear",
 "model.vision_tower.encoder.layers.2.mlp.gate_proj.linear",
 "model.vision_tower.encoder.layers.2.mlp.up_proj.linear",
 "model.vision_tower.encoder.layers.2.mlp.down_proj.linear",
 "model.vision_tower.encoder.layers.3.self_attn.q_proj.linear",
 "model.vision_tower.encoder.layers.3.self_attn.k_proj.linear",
 "model.vision_tower.encoder.layers.3.self_attn.v_proj.linear",
 "model.vision_tower.encoder.layers.3.self_attn.o_proj.linear",
 "model.vision_tower.encoder.layers.3.mlp.gate_proj.linear",
 "model.vision_tower.encoder.layers.3.mlp.up_proj.linear",
 "model.vision_tower.encoder.layers.3.mlp.down_proj.linear",
 "model.vision_tower.encoder.layers.4.self_attn.q_proj.linear",
 "model.vision_tower.encoder.layers.4.self_attn.k_proj.linear",
 "model.vision_tower.encoder.layers.4.self_attn.v_proj.linear",
 "model.vision_tower.encoder.layers.4.self_attn.o_proj.linear",
 "model.vision_tower.encoder.layers.4.mlp.gate_proj.linear",
 "model.vision_tower.encoder.layers.4.mlp.up_proj.linear",
 "model.vision_tower.encoder.layers.4.mlp.down_proj.linear",
 "model.vision_tower.encoder.layers.5.self_attn.q_proj.linear",
 "model.vision_tower.encoder.layers.5.self_attn.k_proj.linear",
 "model.vision_tower.encoder.layers.5.self_attn.v_proj.linear",
 "model.vision_tower.encoder.layers.5.self_attn.o_proj.linear",
 "model.vision_tower.encoder.layers.5.mlp.gate_proj.linear",
 "model.vision_tower.encoder.layers.5.mlp.up_proj.linear",
 "model.vision_tower.encoder.layers.5.mlp.down_proj.linear",
 "model.vision_tower.encoder.layers.6.self_attn.q_proj.linear",
 "model.vision_tower.encoder.layers.6.self_attn.k_proj.linear",
 "model.vision_tower.encoder.layers.6.self_attn.v_proj.linear",
 "model.vision_tower.encoder.layers.6.self_attn.o_proj.linear",
 "model.vision_tower.encoder.layers.6.mlp.gate_proj.linear",
 "model.vision_tower.encoder.layers.6.mlp.up_proj.linear",
 "model.vision_tower.encoder.layers.6.mlp.down_proj.linear",
 "model.vision_tower.encoder.layers.7.self_attn.q_proj.linear",
 "model.vision_tower.encoder.layers.7.self_attn.k_proj.linear",
 "model.vision_tower.encoder.layers.7.self_attn.v_proj.linear",
 "model.vision_tower.encoder.layers.7.self_attn.o_proj.linear",
 "model.vision_tower.encoder.layers.7.mlp.gate_proj.linear",
 "model.vision_tower.encoder.layers.7.mlp.up_proj.linear",
 "model.vision_tower.encoder.layers.7.mlp.down_proj.linear",
 "model.vision_tower.encoder.layers.8.self_attn.q_proj.linear",
 "model.vision_tower.encoder.layers.8.self_attn.k_proj.linear",
 "model.vision_tower.encoder.layers.8.self_attn.v_proj.linear",
 "model.vision_tower.encoder.layers.8.self_attn.o_proj.linear",
 "model.vision_tower.encoder.layers.8.mlp.gate_proj.linear",
 "model.vision_tower.encoder.layers.8.mlp.up_proj.linear",
 "model.vision_tower.encoder.layers.8.mlp.down_proj.linear",
 "model.vision_tower.encoder.layers.9.self_attn.q_proj.linear",
 "model.vision_tower.encoder.layers.9.self_attn.k_proj.linear",
 "model.vision_tower.encoder.layers.9.self_attn.v_proj.linear",
 "model.vision_tower.encoder.layers.9.self_attn.o_proj.linear",
 "model.vision_tower.encoder.layers.9.mlp.gate_proj.linear",
 "model.vision_tower.encoder.layers.9.mlp.up_proj.linear",
 "model.vision_tower.encoder.layers.9.mlp.down_proj.linear",
 "model.vision_tower.encoder.layers.10.self_attn.q_proj.linear",
 "model.vision_tower.encoder.layers.10.self_attn.k_proj.linear",
 "model.vision_tower.encoder.layers.10.self_attn.v_proj.linear",
 "model.vision_tower.encoder.layers.10.self_attn.o_proj.linear",
 "model.vision_tower.encoder.layers.10.mlp.gate_proj.linear",
 "model.vision_tower.encoder.layers.10.mlp.up_proj.linear",
 "model.vision_tower.encoder.layers.10.mlp.down_proj.linear",
 "model.vision_tower.encoder.layers.11.self_attn.q_proj.linear",
 "model.vision_tower.encoder.layers.11.self_attn.k_proj.linear",
 "model.vision_tower.encoder.layers.11.self_attn.v_proj.linear",
 "model.vision_tower.encoder.layers.11.self_attn.o_proj.linear",
 "model.vision_tower.encoder.layers.11.mlp.gate_proj.linear",
 "model.vision_tower.encoder.layers.11.mlp.up_proj.linear",
 "model.vision_tower.encoder.layers.11.mlp.down_proj.linear",
 "model.vision_tower.encoder.layers.12.self_attn.q_proj.linear",
 "model.vision_tower.encoder.layers.12.self_attn.k_proj.linear",
 "model.vision_tower.encoder.layers.12.self_attn.v_proj.linear",
 "model.vision_tower.encoder.layers.12.self_attn.o_proj.linear",
 "model.vision_tower.encoder.layers.12.mlp.gate_proj.linear",
 "model.vision_tower.encoder.layers.12.mlp.up_proj.linear",
 "model.vision_tower.encoder.layers.12.mlp.down_proj.linear",
 "model.vision_tower.encoder.layers.13.self_attn.q_proj.linear",
 "model.vision_tower.encoder.layers.13.self_attn.k_proj.linear",
 "model.vision_tower.encoder.layers.13.self_attn.v_proj.linear",
 "model.vision_tower.encoder.layers.13.self_attn.o_proj.linear",
 "model.vision_tower.encoder.layers.13.mlp.gate_proj.linear",
 "model.vision_tower.encoder.layers.13.mlp.up_proj.linear",
 "model.vision_tower.encoder.layers.13.mlp.down_proj.linear",
 "model.vision_tower.encoder.layers.14.self_attn.q_proj.linear",
 "model.vision_tower.encoder.layers.14.self_attn.k_proj.linear",
 "model.vision_tower.encoder.layers.14.self_attn.v_proj.linear",
 "model.vision_tower.encoder.layers.14.self_attn.o_proj.linear",
 "model.vision_tower.encoder.layers.14.mlp.gate_proj.linear",
 "model.vision_tower.encoder.layers.14.mlp.up_proj.linear",
 "model.vision_tower.encoder.layers.14.mlp.down_proj.linear",
 "model.vision_tower.encoder.layers.15.self_attn.q_proj.linear",
 "model.vision_tower.encoder.layers.15.self_attn.k_proj.linear",
 "model.vision_tower.encoder.layers.15.self_attn.v_proj.linear",
 "model.vision_tower.encoder.layers.15.self_attn.o_proj.linear",
 "model.vision_tower.encoder.layers.15.mlp.gate_proj.linear",
 "model.vision_tower.encoder.layers.15.mlp.up_proj.linear",
 "model.vision_tower.encoder.layers.15.mlp.down_proj.linear",
 "model.vision_tower.encoder.layers.16.self_attn.q_proj.linear",
 "model.vision_tower.encoder.layers.16.self_attn.k_proj.linear",
 "model.vision_tower.encoder.layers.16.self_attn.v_proj.linear",
 "model.vision_tower.encoder.layers.16.self_attn.o_proj.linear",
 "model.vision_tower.encoder.layers.16.mlp.gate_proj.linear",
 "model.vision_tower.encoder.layers.16.mlp.up_proj.linear",
 "model.vision_tower.encoder.layers.16.mlp.down_proj.linear",
 "model.vision_tower.encoder.layers.17.self_attn.q_proj.linear",
 "model.vision_tower.encoder.layers.17.self_attn.k_proj.linear",
 "model.vision_tower.encoder.layers.17.self_attn.v_proj.linear",
 "model.vision_tower.encoder.layers.17.self_attn.o_proj.linear",
 "model.vision_tower.encoder.layers.17.mlp.gate_proj.linear",
 "model.vision_tower.encoder.layers.17.mlp.up_proj.linear",
 "model.vision_tower.encoder.layers.17.mlp.down_proj.linear",
 "model.vision_tower.encoder.layers.18.self_attn.q_proj.linear",
 "model.vision_tower.encoder.layers.18.self_attn.k_proj.linear",
 "model.vision_tower.encoder.layers.18.self_attn.v_proj.linear",
 "model.vision_tower.encoder.layers.18.self_attn.o_proj.linear",
 "model.vision_tower.encoder.layers.18.mlp.gate_proj.linear",
 "model.vision_tower.encoder.layers.18.mlp.up_proj.linear",
 "model.vision_tower.encoder.layers.18.mlp.down_proj.linear",
 "model.vision_tower.encoder.layers.19.self_attn.q_proj.linear",
 "model.vision_tower.encoder.layers.19.self_attn.k_proj.linear",
 "model.vision_tower.encoder.layers.19.self_attn.v_proj.linear",
 "model.vision_tower.encoder.layers.19.self_attn.o_proj.linear",
 "model.vision_tower.encoder.layers.19.mlp.gate_proj.linear",
 "model.vision_tower.encoder.layers.19.mlp.up_proj.linear",
 "model.vision_tower.encoder.layers.19.mlp.down_proj.linear",
 "model.vision_tower.encoder.layers.20.self_attn.q_proj.linear",
 "model.vision_tower.encoder.layers.20.self_attn.k_proj.linear",
 "model.vision_tower.encoder.layers.20.self_attn.v_proj.linear",
 "model.vision_tower.encoder.layers.20.self_attn.o_proj.linear",
 "model.vision_tower.encoder.layers.20.mlp.gate_proj.linear",
 "model.vision_tower.encoder.layers.20.mlp.up_proj.linear",
 "model.vision_tower.encoder.layers.20.mlp.down_proj.linear",
 "model.vision_tower.encoder.layers.21.self_attn.q_proj.linear",
 "model.vision_tower.encoder.layers.21.self_attn.k_proj.linear",
 "model.vision_tower.encoder.layers.21.self_attn.v_proj.linear",
 "model.vision_tower.encoder.layers.21.self_attn.o_proj.linear",
 "model.vision_tower.encoder.layers.21.mlp.gate_proj.linear",
 "model.vision_tower.encoder.layers.21.mlp.up_proj.linear",
 "model.vision_tower.encoder.layers.21.mlp.down_proj.linear",
 "model.vision_tower.encoder.layers.22.self_attn.q_proj.linear",
 "model.vision_tower.encoder.layers.22.self_attn.k_proj.linear",
 "model.vision_tower.encoder.layers.22.self_attn.v_proj.linear",
 "model.vision_tower.encoder.layers.22.self_attn.o_proj.linear",
 "model.vision_tower.encoder.layers.22.mlp.gate_proj.linear",
 "model.vision_tower.encoder.layers.22.mlp.up_proj.linear",
 "model.vision_tower.encoder.layers.22.mlp.down_proj.linear",
 "model.vision_tower.encoder.layers.23.self_attn.q_proj.linear",
 "model.vision_tower.encoder.layers.23.self_attn.k_proj.linear",
 "model.vision_tower.encoder.layers.23.self_attn.v_proj.linear",
 "model.vision_tower.encoder.layers.23.self_attn.o_proj.linear",
 "model.vision_tower.encoder.layers.23.mlp.gate_proj.linear",
 "model.vision_tower.encoder.layers.23.mlp.up_proj.linear",
 "model.vision_tower.encoder.layers.23.mlp.down_proj.linear",
 "model.vision_tower.encoder.layers.24.self_attn.q_proj.linear",
 "model.vision_tower.encoder.layers.24.self_attn.k_proj.linear",
 "model.vision_tower.encoder.layers.24.self_attn.v_proj.linear",
 "model.vision_tower.encoder.layers.24.self_attn.o_proj.linear",
 "model.vision_tower.encoder.layers.24.mlp.gate_proj.linear",
 "model.vision_tower.encoder.layers.24.mlp.up_proj.linear",
 "model.vision_tower.encoder.layers.24.mlp.down_proj.linear",
 "model.vision_tower.encoder.layers.25.self_attn.q_proj.linear",
 "model.vision_tower.encoder.layers.25.self_attn.k_proj.linear",
 "model.vision_tower.encoder.layers.25.self_attn.v_proj.linear",
 "model.vision_tower.encoder.layers.25.self_attn.o_proj.linear",
 "model.vision_tower.encoder.layers.25.mlp.gate_proj.linear",
 "model.vision_tower.encoder.layers.25.mlp.up_proj.linear",
 "model.vision_tower.encoder.layers.25.mlp.down_proj.linear",
 "model.vision_tower.encoder.layers.26.self_attn.q_proj.linear",
 "model.vision_tower.encoder.layers.26.self_attn.k_proj.linear",
 "model.vision_tower.encoder.layers.26.self_attn.v_proj.linear",
 "model.vision_tower.encoder.layers.26.self_attn.o_proj.linear",
 "model.vision_tower.encoder.layers.26.mlp.gate_proj.linear",
 "model.vision_tower.encoder.layers.26.mlp.up_proj.linear",
 "model.vision_tower.encoder.layers.26.mlp.down_proj.linear",
 "model.embed_vision.embedding_projection",
 "lm_head"
 ],
 "kv_cache_scheme": null,
 "quant_method": "compressed-tensors",
 "quantization_status": "compressed",
 "sparsity_config": {},
 "total_num_heads": 32,
 "total_num_kv_heads": 16,
 "transform_config": {},
 "version": "0.14.1.a20260326"
 },
 "text_config": {
 "attention_bias": false,
 "attention_dropout": 0.0,
 "attention_k_eq_v": true,
 "bos_token_id": 2,
 "dtype": "float16",
 "enable_moe_block": false,
 "eos_token_id": 1,
 "expert_intermediate_size": null,
 "final_logit_softcapping": 30.0,
 "head_dim": 256,
 "hidden_activation": "gelu_pytorch_tanh",
 "hidden_size": 5376,
 "hidden_size_per_layer_input": 0,
 "initializer_range": 0.02,
 "intermediate_size": 21504,
 "layer_types": [
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "full_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "full_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "full_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "full_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "full_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "full_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "full_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "full_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "full_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "full_attention"
 ],
 "max_position_embeddings": 262144,
 "model_type": "gemma4_text",
 "moe_intermediate_size": null,
 "num_attention_heads": 32,
 "num_experts": null,
 "num_hidden_layers": 60,
 "num_key_value_heads": 16,
 "num_kv_shared_layers": 0,
 "pad_token_id": 0,
 "per_layer_config": {
 "05": {
 "head_dim": 512,
 "num_key_value_heads": 4
 },
 "11": {
 "head_dim": 512,
 "num_key_value_heads": 4
 },
 "17": {
 "head_dim": 512,
 "num_key_value_heads": 4
 },
 "23": {
 "head_dim": 512,
 "num_key_value_heads": 4
 },
 "29": {
 "head_dim": 512,
 "num_key_value_heads": 4
 },
 "35": {
 "head_dim": 512,
 "num_key_value_heads": 4
 },
 "41": {
 "head_dim": 512,
 "num_key_value_heads": 4
 },
 "47": {
 "head_dim": 512,
 "num_key_value_heads": 4
 },
 "53": {
 "head_dim": 512,
 "num_key_value_heads": 4
 },
 "59": {
 "head_dim": 512,
 "num_key_value_heads": 4
 }
 },
 "rms_norm_eps": 1e-06,
 "rope_parameters": {
 "full_attention": {
 "partial_rotary_factor": 0.25,
 "rope_theta": 1000000.0,
 "rope_type": "proportional"
 },
 "sliding_attention": {
 "rope_theta": 10000.0,
 "rope_type": "default"
 }
 },
 "sliding_window": 1024,
 "tie_word_embeddings": true,
 "top_k_experts": null,
 "use_bidirectional_attention": "vision",
 "use_cache": true,
 "use_double_wide_mlp": false,
 "vocab_size": 262144,
 "vocab_size_per_layer_input": 262144
 },
 "tie_word_embeddings": true,
 "transformers_version": "5.23.0",
 "video_token_id": 258884,
 "vision_config": {
 "attention_bias": false,
 "attention_dropout": 0.0,
 "default_output_length": 280,
 "dtype": "bfloat16",
 "global_head_dim": 72,
 "head_dim": 72,
 "hidden_activation": "gelu_pytorch_tanh",
 "hidden_size": 1152,
 "initializer_range": 0.02,
 "intermediate_size": 4304,
 "max_position_embeddings": 131072,
 "model_type": "gemma4_vision",
 "num_attention_heads": 16,
 "num_hidden_layers": 27,
 "num_key_value_heads": 16,
 "patch_size": 16,
 "pooling_kernel_size": 3,
 "position_embedding_size": 10240,
 "rms_norm_eps": 1e-06,
 "rope_parameters": {
 "rope_theta": 100.0,
 "rope_type": "axial"
 },
 "standardize": true,
 "use_clipped_linears": false
 },
 "vision_soft_tokens_per_image": 280
 },
hf_text_config=Gemma4TextConfig {
 "attention_bias": false,
 "attention_dropout": 0.0,
 "attention_k_eq_v": true,
 "bos_token_id": 2,
 "dtype": "float16",
 "enable_moe_block": false,
 "eos_token_id": 1,
 "expert_intermediate_size": null,
 "final_logit_softcapping": 30.0,
 "head_dim": 256,
 "hidden_activation": "gelu_pytorch_tanh",
 "hidden_size": 5376,
 "hidden_size_per_layer_input": 0,
 "initializer_range": 0.02,
 "intermediate_size": 21504,
 "layer_types": [
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "full_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "full_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "full_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "full_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "full_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "full_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "full_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "full_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "full_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "sliding_attention",
 "full_attention"
 ],
 "max_position_embeddings": 262144,
 "model_type": "gemma4_text",
 "moe_intermediate_size": null,
 "num_attention_heads": 32,
 "num_experts": null,
 "num_hidden_layers": 60,
 "num_key_value_heads": 16,
 "num_kv_shared_layers": 0,
 "pad_token_id": 0,
 "per_layer_config": {
 "05": {
 "head_dim": 512,
 "num_key_value_heads": 4
 },
 "11": {
 "head_dim": 512,
 "num_key_value_heads": 4
 },
 "17": {
 "head_dim": 512,
 "num_key_value_heads": 4
 },
 "23": {
 "head_dim": 512,
 "num_key_value_heads": 4
 },
 "29": {
 "head_dim": 512,
 "num_key_value_heads": 4
 },
 "35": {
 "head_dim": 512,
 "num_key_value_heads": 4
 },
 "41": {
 "head_dim": 512,
 "num_key_value_heads": 4
 },
 "47": {
 "head_dim": 512,
 "num_key_value_heads": 4
 },
 "53": {
 "head_dim": 512,
 "num_key_value_heads": 4
 },
 "59": {
 "head_dim": 512,
 "num_key_value_heads": 4
 }
 },
 "rms_norm_eps": 1e-06,
 "rope_parameters": {
 "full_attention": {
 "partial_rotary_factor": 0.25,
 "rope_theta": 1000000.0,
 "rope_type": "proportional"
 },
 "sliding_attention": {
 "rope_theta": 10000.0,
 "rope_type": "default"
 }
 },
 "sliding_window": 1024,
 "tie_word_embeddings": true,
 "top_k_experts": null,
 "transformers_version": "5.23.0",
 "use_bidirectional_attention": "vision",
 "use_cache": true,
 "use_double_wide_mlp": false,
 "vocab_size": 262144,
 "vocab_size_per_layer_input": 262144
 },
word_embeddings_untied_by_checkpoint=False,
hf_config_path=None,
allowed_local_media_path='',
allowed_media_domains=None,
revision=None,
code_revision=None,
tokenizer_revision=None,
max_model_len=16000,
spec_target_max_model_len=None,
quantization='compressed-tensors',
quantization_config=None,
allow_deprecated_quantization=False,
enforce_eager=False,
enable_return_routed_experts=False,
return_sampling_mask=False,
max_logprobs=20,
logprobs_mode='raw_logprobs',
use_fp64_gumbel=False,
enable_trace_replay=False,
disable_sliding_window=False,
disable_cascade_attn=True,
skip_tokenizer_init=False,
enable_prompt_embeds=False,
served_model_name='debug-model',
config_format='auto',
hf_token=None,
hf_overrides={},
model_class_overrides={},
generation_config='auto',
override_generation_config={},
enable_sleep_mode=False,
sleep_mode_backend='cumem',
enable_nccl_comm_suspend=False,
enable_cumem_allocator=False,
model_impl='auto',
logits_processors=None,
io_processor_plugin=None,
renderer_num_workers=1,
pooler_config=None,
multimodal_config=MultiModalConfig(language_model_only=False,
limit_per_prompt={'video': VideoDummyOptions(count=0,
num_frames=None,
width=None,
height=None)},
enable_mm_embeds=False,
media_io_kwargs={},
mm_processor_kwargs=None,
mm_device_do_normalize=False,
mm_processor_cache_gb=4.0,
mm_processor_cache_type='lru',
mm_hasher_algorithm='blake3',
mm_shm_cache_max_object_size_mb=128,
mm_encoder_only=False,
mm_encoder_tp_mode='weights',
mm_encoder_attn_backend=None,
mm_encoder_attn_dtype=None,
mm_encoder_fp8_scale_path=None,
mm_encoder_fp8_scale_save_path=None,
mm_encoder_fp8_scale_save_margin=1.5,
interleave_mm_strings=False,
skip_mm_profiling=False,
video_pruning_rate=None,
video_pruning_method='evs',
mm_tensor_ipc='direct_rpc',
allow_missing_mm_embeddings=False,
mm_ipc_gpu_memory_gb=0.0))
```
# **Gemma4-31B-it-AWQ-4bit 模型配置整理**

从配置角度，可以将其分成 **6 个主要类别**：

1. 模型基本信息
2. 模型量化配置
3. 文本模型架构
4. Attention 与 RoPE 配置
5. 视觉模型配置
6. vLLM 推理运行配置

其中最值得关注的是：**60 层文本模型、混合 Full/Sliding Attention、特殊层 KV Head 配置、AWQ 4bit 量化，以及多模态视觉编码器。**

## **1. 模型基本信息（Model Metadata）**

| 参数                        | 值                                | 含义                            |
| ------------------------- | -------------------------------- | ----------------------------- |
| `model_type`              | `gemma4`                         | 模型架构类型                        |
| `architectures`           | `Gemma4ForConditionalGeneration` | HuggingFace 模型入口类             |
| `model`                   | 本地 snapshot 路径                   | 模型权重所在目录                      |
| `dtype`                   | `float16`                        | 文本模型默认计算数据类型                  |
| `transformers_version`    | `5.23.0`                         | Transformers 配置版本             |
| `max_position_embeddings` | `262144`                         | 模型架构支持的最大位置长度                 |
| `vocab_size`              | `262144`                         | 词表大小                          |
| `tie_word_embeddings`     | `true`                           | 输入 Embedding 与输出 LM Head 共享权重 |

注意：`max_position_embeddings=262144` 是模型架构配置，不代表本次 vLLM 实际允许这么长的上下文。

## **2. 量化配置（Quantization）**

AWQ 4bit

量化信息位于 `quantization_config`。

| 参数                    | 值                    | 含义                 |
| --------------------- | -------------------- | ------------------ |
| `quant_method`        | `compressed-tensors` | vLLM 使用的量化格式管理方案   |
| `format`              | `pack-quantized`     | 量化权重打包存储格式         |
| `quantization_status` | `compressed`         | 权重处于压缩量化状态         |
| `num_bits`            | `4`                  | 权重使用 4 bit 表示      |
| `type`                | `int`                | 整数量化               |
| `strategy`            | `group`              | Group-wise 分组量化    |
| `group_size`          | `32`                 | 每组 32 个权重共享量化参数    |
| `symmetric`           | `false`              | 非对称量化              |
| `zp_dtype`            | `int8`               | Zero Point 使用 int8 |
| `dynamic`             | `false`              | 静态量化配置             |

**特殊参数：**

`ignore`：指定不进行该量化处理的模块。

从配置可以看出：

- Vision Tower 的 27 层 Encoder 中，Attention 和 MLP 的 Linear 被排除。
- `model.embed_vision.embedding_projection` 被排除。
- `lm_head` 被排除。

因此，不能简单认为整个多模态模型的所有权重都是 INT4。

## **3. 文本模型架构（Text Model）**

核心配置位于 `text_config`。

### **3.1 模型规模与 Transformer 结构**

| 参数                    | 值                   | 含义                         |
| --------------------- | ------------------- | -------------------------- |
| `hidden_size`         | 5376                | Transformer 隐藏层维度          |
| `num_hidden_layers`   | 60                  | Transformer 层数             |
| `intermediate_size`   | 21504               | FFN 中间层维度                  |
| `num_attention_heads` | 32                  | 默认 Attention Query Head 数量 |
| `num_key_value_heads` | 16                  | 默认 KV Head 数量              |
| `head_dim`            | 256                 | 默认 Head 维度                 |
| `hidden_activation`   | `gelu_pytorch_tanh` | FFN 激活函数                   |
| `rms_norm_eps`        | `1e-6`              | RMSNorm 数值稳定参数             |
| `enable_moe_block`    | `false`             | 未启用 MoE Block              |

需要特别注意：

`num_attention_heads=32`、`num_key_value_heads=16`、`head_dim=256` 是默认配置，不能代表所有层。

### **3.2 Attention 类型**

`layer_types` 定义了 60 层各自使用的 Attention 类型。

| 参数                  | 值              | 含义                        |
| ------------------- | -------------- | ------------------------- |
| `layer_types`       | Sliding / Full | 每层 Attention 类型           |
| `sliding_window`    | 1024           | Sliding Attention 的窗口大小   |
| `use_cache`         | `true`         | 启用 KV Cache               |
| `attention_bias`    | `false`        | Attention Linear 不使用 Bias |
| `attention_dropout` | `0.0`          | Attention Dropout         |
| `attention_k_eq_v`  | `true`         | 配置中 K/V 具有相同的相关结构         |

60 层的分布：

- Sliding Attention：50 层
- Full Attention：10 层

Full Attention 分布在第：

`5、11、17、23、29、35、41、47、53、59` 层（从 0 开始）。

其余层使用 Sliding Attention。

**架构特点：** 大部分层使用局部窗口 Attention，周期性插入 Full Attention，以兼顾局部计算效率和全局信息交互。

## **4. 特殊 Attention 与 KV 配置**

这是该模型比较值得关注的部分，尤其是后续分析 vLLM KV Cache 分配时。

`per_layer_config` 定义了部分特殊层的独立参数。

| 层类型                | Head 数量 | KV Head 数量 | Head Dim |
| ------------------ | ------- | ---------- | -------- |
| 普通层                | 32      | 16         | 256      |
| Full Attention 特殊层 | 32      | 4          | 512      |

特殊层为：

`05、11、17、23、29、35、41、47、53、59`

也就是 10 个 Full Attention 层。

这意味着：

- 普通层采用 16 个 KV Heads。
- 特殊层采用 4 个 KV Heads。
- 特殊层的 Head Dim 从 256 增加到 512。

另外，RoPE 配置也区分两种 Attention：

| 参数                      | Full Attention | Sliding Attention |
| ----------------------- | -------------- | ----------------- |
| `rope_type`             | proportional   | default           |
| `rope_theta`            | 1000000        | 10000             |
| `partial_rotary_factor` | 0.25           | 未指定               |

这说明两种 Attention 使用不同的 RoPE 配置。

## **5. 视觉模型配置（Vision Model）**

视觉模型配置位于 `vision_config`。

| 参数                             | 值               | 含义                     |
| ------------------------------ | --------------- | ---------------------- |
| `model_type`                   | `gemma4_vision` | 视觉模型类型                 |
| `hidden_size`                  | 1152            | 视觉隐藏层维度                |
| `num_hidden_layers`            | 27              | Vision Transformer 层数  |
| `num_attention_heads`          | 16              | Attention Head 数量      |
| `num_key_value_heads`          | 16              | KV Head 数量             |
| `head_dim`                     | 72              | Head 维度                |
| `intermediate_size`            | 4304            | FFN 中间层维度              |
| `patch_size`                   | 16              | 图像 Patch 大小            |
| `default_output_length`        | 280             | 默认图像输出 Soft Tokens 数量  |
| `vision_soft_tokens_per_image` | 280             | 每张图像对应的 Soft Tokens 数量 |
| `max_position_embeddings`      | 131072          | 视觉位置编码长度               |
| `dtype`                        | `bfloat16`      | 视觉模型数据类型               |

注意：

这里的 Vision Encoder 与 Text Transformer 是两套不同的网络结构。

大致处理关系：

```
输入图像
   |
   v
Vision Patch Embedding
   |
   v
Vision Transformer (27 Layers)
   |
   v
Vision Projection
   |
   v
280 Vision Soft Tokens
   |
   v
Text Model (60 Layers)
```

## **6. vLLM 推理运行配置（Runtime）**

这一部分不是模型本身的架构，而是本次启动 vLLM 时的运行参数。

| 参数                       | 值                    | 含义                    |
| ------------------------ | -------------------- | --------------------- |
| `runner`                 | `auto`               | 自动选择执行类型              |
| `model_impl`             | `auto`               | 自动选择模型实现              |
| `max_model_len`          | 16000                | 本次最大上下文长度             |
| `quantization`           | `compressed-tensors` | 使用的量化实现               |
| `dtype`                  | `float16`            | 默认模型计算数据类型            |
| `enforce_eager`          | `false`              | 允许使用 CUDA Graph 等执行优化 |
| `disable_sliding_window` | `false`              | 不禁用 Sliding Attention |
| `disable_cascade_attn`   | `true`               | 禁用 Cascade Attention  |
| `max_logprobs`           | 20                   | 最大 Logprobs 返回数量      |
| `seed`                   | 0                    | 随机种子                  |
| `served_model_name`      | `debug-model`        | API 对外暴露的模型名称         |

### **多模态运行配置**

| 参数                        | 值         | 含义                  |
| ------------------------- | --------- | ------------------- |
| `language_model_only`     | `false`   | 不仅运行语言模型            |
| `limit_per_prompt.video`  | `0`       | 禁止输入视频              |
| `mm_processor_cache_gb`   | `4.0`     | 多模态处理缓存容量           |
| `mm_processor_cache_type` | `lru`     | LRU 缓存策略            |
| `mm_hasher_algorithm`     | `blake3`  | 多模态缓存 Hash 算法       |
| `mm_encoder_tp_mode`      | `weights` | 多模态 Encoder 的 TP 模式 |

## **7. 配置分类总表**

| 大类           | 核心参数                                                  | 主要作用              |
| ------------ | ----------------------------------------------------- | ----------------- |
| 模型基本信息       | `architectures`、`model_type`、`dtype`                  | 确定模型类型及基础属性       |
| 量化配置         | `num_bits`、`group_size`、`quant_method`                | 决定权重压缩与量化方式       |
| 文本模型         | `hidden_size`、`num_hidden_layers`、`intermediate_size` | 定义 Transformer 主体 |
| Attention    | `layer_types`、`num_attention_heads`、`sliding_window`  | 定义注意力结构           |
| KV Cache     | `num_key_value_heads`、`head_dim`、`per_layer_config`   | 决定各层 KV 的维度结构     |
| RoPE         | `rope_parameters`                                     | 定义位置编码方式          |
| 视觉模型         | `vision_config`、`patch_size`、`default_output_length`  | 定义视觉编码器           |
| vLLM Runtime | `max_model_len`、`enforce_eager`、`quantization`        | 控制推理执行行为          |
| 多模态          | `multimodal_config`                                   | 控制图像、视频等输入处理      |

**后续分析 vLLM 源码时，建议重点关注以下三个配置入口：**

1. `text_config`：决定文本模型的层结构、Attention 类型和 KV Cache 维度。
2. `quantization_config`：决定权重加载时如何进行量化格式解析和加载。
3. `vision_config`：决定视觉模型的结构，以及多模态模型如何处理图像输入。

特别是 `per_layer_config`，它意味着 **KV Cache 不能简单地按照所有层使用相同 Head Dim 和 KV Head 数量来理解**。在分析 `KVCacheSpec`、KV Cache 分配和底层 Tensor Layout 时，需要考虑不同层的配置差异。
