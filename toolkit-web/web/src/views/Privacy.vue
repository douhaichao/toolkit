<script setup>
import LegalPage from '../components/LegalPage.vue'
</script>

<template>
  <LegalPage title="隐私说明模板">
    <p>{{ $t("运营主体与联系方式待填写。") }}</p>
    <p>{{ $t("逐项填写处理目的、数据类别、处理依据、保存期限、第三方接收方及权利行使渠道。") }}</p>
    <p>{{ $t("请补充生效日期及适用版本。") }}</p>
  </LegalPage>
</template>
