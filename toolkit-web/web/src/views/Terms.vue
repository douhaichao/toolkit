<script setup>
import LegalPage from '../components/LegalPage.vue'
</script>

<template>
  <LegalPage title="服务条款模板">
    <p>{{ $t("运营主体与联系方式待填写。") }}</p>
    <p>{{ $t("填写服务范围、费用与退款、使用限制、账号注销、争议解决及适用地区。") }}</p>
    <p>{{ $t("请补充生效日期及适用版本。") }}</p>
  </LegalPage>
</template>
